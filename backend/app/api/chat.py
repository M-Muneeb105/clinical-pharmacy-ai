from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Dict, Optional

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

        # 2. Load Previous Conversation History from DB (Before saving new message)
        past_messages = (
            db.query(Message)
            .filter(Message.conversation_id == conversation.id)
            .order_by(Message.id.asc())
            .all()
        )
        # Keep last 10 messages for clean multi-turn memory
        recent_history = [
            {"sender": m.sender, "content": m.content}
            for m in past_messages[-10:]
        ]

        # 3. Save Current User Message
        user_msg = Message(conversation_id=conversation.id, sender="user", content=request.query)
        db.add(user_msg)
        db.commit()

        # 4. Context-Aware DRAP Integration (Current Query + Recent User Turns)
        recent_user_text = " ".join(
            [m["content"] for m in recent_history[-4:] if m["sender"] == "user"]
        )
        combined_brand_scan_text = f"{recent_user_text} {request.query}".strip()
        found_brands = scan_text_for_brands(combined_brand_scan_text)

        # Anchor short follow-up queries to the previous user topic for accurate RAG retrieval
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
            # Remove duplicates while preserving order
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

        # 5. Retrieve Context (safe fallback if embedding quota / RAG fails)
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

        # 6. Get Response from LLM with Full Conversation Memory
        llm_answer = await get_llm_response(
            user_message=request.query, 
            context=context_text,
            chat_history=recent_history
        )

        if rag_fallback_reason:
            llm_answer = (
                f"{llm_answer}\n\n"
                f"*Note: Clinical database (RAG) search was temporarily skipped ({rag_fallback_reason}). "
                "Please verify critical dosing and guideline details from official references.*"
            )

        # 7. Save AI Message
        ai_msg = Message(conversation_id=conversation_id, sender="assistant", content=llm_answer)
        db.add(ai_msg)
        db.commit()

        # 8. Return Response
        return ChatResponse(
            answer=llm_answer,
            sources_used=sources,
            conversation_id=conversation_id
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Chatbot error: {str(e)}")

# Endpoint to get all conversations for sidebar
@router.get("/history", response_model=List[ConversationResponse])
async def get_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    conversations = db.query(Conversation).filter(Conversation.user_id == current_user.id).order_by(Conversation.updated_at.desc()).all()
    return conversations

# Endpoint to get messages of a specific conversation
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

# Endpoint to Rename Conversation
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

# Endpoint to Delete Conversation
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
    
    return {"message": "Conversation deleted successfully"}import json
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


# System instruction so the LLM can emit UI control actions in real time
ACTION_ROUTER_INSTRUCTIONS = """
[REAL-TIME APP CONTROL MODE]
You are also the command controller for this Hospital Command Center web app.
If the user asks to OPEN a screen, FILL a form, ADD/UPDATE patient/workflow data, SEND to pharmacist/nurse, APPROVE/REJECT/SUGGEST, DISCHARGE, or CHECK workflow/patient status — regardless of spelling, Urdu, Roman Urdu, or English — append a SINGLE JSON action block at the very end of your response inside ```action ... ``` tags.

Available action types:
1. Open screen (split-screen with chat):
   ```action
   {"type": "open_screen", "screen": "workflow" | "patient_files" | "case_solver" | "chat"}