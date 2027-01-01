import json
import re
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Any, List, Dict, Optional

from backend.app.integrations.drap import scan_text_for_brands
from backend.app.db.session import get_db
from backend.app.api.dependencies import get_current_user
from backend.app.models.user import User
from backend.app.models.conversation import Conversation
from backend.app.models.message import Message
from backend.app.rag.retrieval import retrieve_relevant_chunks
from backend.app.agents.llm_client import get_llm_response

router = APIRouter(
    prefix="/chat",
    tags=["Chatbot"]
)

# Schemas
class ChatRequest(BaseModel):
    query: str
    chat_history: Optional[List[Dict[str, str]]] = None
    conversation_id: Optional[int] = None

class ChatResponse(BaseModel):
    answer: str
    sources_used: List[str]
    conversation_id: int
    action: Optional[Dict[str, Any]] = None

class ConversationResponse(BaseModel):
    id: int
    title: str
    class Config:
        from_attributes = True

class MessageResponse(BaseModel):
    sender: str
    content: str
    class Config:
        from_attributes = True

class RenameRequest(BaseModel):
    title: str


# Real-time app control instructions (no triple quotes used to prevent copy/paste syntax errors)
ACTION_ROUTER_INSTRUCTIONS = "\n".join([
    "[REAL-TIME APP CONTROL MODE]",
    "You are also the command controller for this Hospital Command Center web app.",
    "If the user asks to OPEN a screen, FILL a form, ADD/UPDATE patient/workflow data, SEND to pharmacist/nurse, APPROVE/REJECT/SUGGEST, DISCHARGE, or CHECK workflow/patient status — regardless of spelling, Urdu, Roman Urdu, or English — append a SINGLE JSON action block at the very end of your response inside [ACTION]...[/ACTION] tags.",
    "",
    "Available action types:",
    "1. Open screen (split-screen with chat):",
    '   [ACTION]{"type": "open_screen", "screen": "workflow"}[/ACTION]',
    '   (screen values: "workflow", "patient_files", "case_solver", "chat")',
    "2. Open & pre-fill Closed-Loop Workflow New Rx form:",
    '   [ACTION]{"type": "fill_workflow_new_rx", "case_id": "", "name": "", "age": "", "sex": "Male", "weight": "", "bp": "", "diagnosis": "", "phase": "Indoor", "notes": ""}[/ACTION]',
    "3. Workflow status / handoff action:",
    '   [ACTION]{"type": "workflow_action", "command": "send_to_pharmacist", "case_id": "", "notes": ""}[/ACTION]',
    '   (command values: "send_to_pharmacist", "approve", "reject", "suggest", "send_to_nurse", "check_pending", "check_status")',
    "4. Create or update a Patient File:",
    '   [ACTION]{"type": "upsert_patient_file", "case_id": "", "name": "", "age": "", "sex": "", "diagnosis": "", "type": "inpatient", "vitals": "", "daily_note": "", "med_and_duration": "", "therapy_change": "", "discharge": false}[/ACTION]',
    "",
    "Rules:",
    "- Only include the [ACTION]...[/ACTION] block when the user is clearly asking to control the app UI or update workflow/patient data.",
    "- For normal clinical questions (dosing, interactions, side effects, DRAP brands), answer normally with NO [ACTION] block.",
    "- Keep your visible text reply concise and natural (matching the user's language: Roman Urdu / Urdu / English).",
])


def extract_action_block(llm_text: str):
    """Extract optional [ACTION]{...}[/ACTION] JSON block from LLM output."""
    pattern = r"\[ACTION\]\s*(\{[\s\S]*?\})\s*\[/ACTION\]"
    match = re.search(pattern, llm_text, flags=re.IGNORECASE)
    if not match:
        return llm_text.strip(), None

    raw_json = match.group(1).strip()
    clean_text = re.sub(pattern, "", llm_text, flags=re.IGNORECASE).strip()

    try:
        parsed_action = json.loads(raw_json)
        if isinstance(parsed_action, dict) and parsed_action.get("type"):
            return clean_text, parsed_action
    except json.JSONDecodeError as e:
        print(f"[Action Router] Invalid JSON from LLM: {e} | Raw: {raw_json}")

    return clean_text, None


@router.post("/ask", response_model=ChatResponse)
async def ask_chatbot(
    request: ChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        # 1. Manage Conversation
        if request.conversation_id:
            conversation = db.query(Conversation).filter(
                Conversation.id == request.conversation_id,
                Conversation.user_id == current_user.id
            ).first()
            if not conversation:
                raise HTTPException(status_code=404, detail="Conversation not found")
        else:
            title = request.query[:30] + "..." if len(request.query) > 30 else request.query
            conversation = Conversation(user_id=current_user.id, title=title)
            db.add(conversation)
            db.commit()
            db.refresh(conversation)

        # 2. Load Previous Conversation History from DB
        past_messages = (
            db.query(Message)
            .filter(Message.conversation_id == conversation.id)
            .order_by(Message.id.asc())
            .all()
        )
        recent_history = [
            {"sender": m.sender, "content": m.content}
            for m in past_messages[-10:]
        ]

        # 3. Save Current User Message
        user_msg = Message(conversation_id=conversation.id, sender="user", content=request.query)
        db.add(user_msg)
        db.commit()

        # 4. Context-Aware DRAP Integration
        recent_user_text = " ".join(
            [m["content"] for m in recent_history[-4:] if m["sender"] == "user"]
        )
        combined_brand_scan_text = f"{recent_user_text} {request.query}".strip()
        found_brands = scan_text_for_brands(combined_brand_scan_text)

        last_user_turn = next(
            (m["content"] for m in reversed(recent_history) if m["sender"] == "user"),
            ""
        )
        if len(request.query.split()) <= 8 and last_user_turn:
            search_query = f"{last_user_turn} {request.query}"
        else:
            search_query = request.query

        brand_mapping_context = ""
        if found_brands:
            seen = set()
            unique_brands = []
            for item in found_brands:
                key = item["brand"].lower()
                if key not in seen:
                    seen.add(key)
                    unique_brands.append(item)

            generic_terms = [item["generic"] for item in unique_brands]
            search_query += " " + " ".join(generic_terms)
            brand_info = ", ".join(
                [f"'{item['brand']}' is a Pakistani brand for '{item['generic']}'" for item in unique_brands]
            )
            brand_mapping_context = (
                f"\n\n[IMPORTANT CLINICAL MAPPING: {brand_info}. "
                f"Keep your response focused on the medication(s) being discussed in this conversation.]"
            )

        conversation_id = conversation.id

        # 5. Retrieve Context (safe fallback if RAG fails)
        rag_fallback_reason = None
        try:
            retrieved_chunks = retrieve_relevant_chunks(db=db, query=search_query, top_k=3)
        except Exception as rag_error:
            retrieved_chunks = []
            error_text = str(rag_error).lower()
            if "429" in error_text or "resource_exhausted" in error_text or "quota" in error_text:
                rag_fallback_reason = "daily embedding quota reached"
            else:
                rag_fallback_reason = "temporary search issue"
                try:
                    db.rollback()
                except Exception:
                    pass
            print(f"[RAG Fallback] Skipping vector retrieval: {rag_error}")

        if not retrieved_chunks:
            if rag_fallback_reason:
                context_text = (
                    f"Database retrieval was temporarily skipped ({rag_fallback_reason}). "
                    "Answer carefully using general clinical pharmacology knowledge, "
                    "keeping any DRAP brand mapping below in mind."
                )
            else:
                context_text = "No specific clinical context found in the database."
            sources = []
        else:
            context_text = "\n\n".join([f"Source: {chunk['source']}\n{chunk['content']}" for chunk in retrieved_chunks])
            sources = list(set([chunk['source'] for chunk in retrieved_chunks]))

        if brand_mapping_context:
            context_text += brand_mapping_context

        # Attach Real-Time Action Router instructions
        context_text += f"\n\n{ACTION_ROUTER_INSTRUCTIONS}"

        # 6. Get Response from LLM with Full Conversation Memory
        raw_llm_answer = await get_llm_response(
            user_message=request.query,
            context=context_text,
            chat_history=recent_history
        )

        # Extract optional structured action JSON
        llm_answer, action_payload = extract_action_block(raw_llm_answer)

        if rag_fallback_reason and not action_payload:
            llm_answer = (
                f"{llm_answer}\n\n"
                f"*Note: Clinical database (RAG) search was temporarily skipped ({rag_fallback_reason}). "
                "Please verify critical dosing and guideline details from official references.*"
            )

        # 7. Save clean AI Message
        ai_msg = Message(conversation_id=conversation_id, sender="assistant", content=llm_answer)
        db.add(ai_msg)
        db.commit()

        # 8. Return Response with optional action
        return ChatResponse(
            answer=llm_answer,
            sources_used=sources,
            conversation_id=conversation_id,
            action=action_payload
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Chatbot error: {str(e)}")


@router.get("/history", response_model=List[ConversationResponse])
async def get_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    conversations = db.query(Conversation).filter(Conversation.user_id == current_user.id).order_by(Conversation.updated_at.desc()).all()
    return conversations


@router.get("/history/{conversation_id}", response_model=List[MessageResponse])
async def get_conversation_messages(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    conversation = db.query(Conversation).filter(Conversation.id == conversation_id, Conversation.user_id == current_user.id).first()
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")

    messages = db.query(Message).filter(Message.conversation_id == conversation_id).order_by(Message.id.asc()).all()
    return messages


@router.put("/history/{conversation_id}")
async def rename_conversation(
    conversation_id: int,
    request: RenameRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    conversation = db.query(Conversation).filter(
        Conversation.id == conversation_id,
        Conversation.user_id == current_user.id
    ).first()

    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")

    conversation.title = request.title
    db.commit()

    return {"message": "Conversation renamed successfully", "new_title": conversation.title}


@router.delete("/history/{conversation_id}")
async def delete_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    conversation = db.query(Conversation).filter(
        Conversation.id == conversation_id,
        Conversation.user_id == current_user.id
    ).first()

    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")

    db.query(Message).filter(Message.conversation_id == conversation_id).delete(synchronize_session=False)
    db.delete(conversation)
    db.commit()

    return {"message": "Conversation deleted successfully"}