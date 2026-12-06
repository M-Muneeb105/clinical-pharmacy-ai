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

# NAYA SCHEMA: Chat Rename ke liye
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

        # 2. Save User Message
        user_msg = Message(conversation_id=conversation.id, sender="user", content=request.query)
        db.add(user_msg)
        db.commit()

        # 3. DRAP Integration
        found_brands = scan_text_for_brands(request.query)
        search_query = request.query
        brand_mapping_context = ""

        if found_brands:
            generic_terms = [item['generic'] for item in found_brands]
            search_query += " " + " ".join(generic_terms)
            brand_info = ", ".join([f"'{item['brand']}' is a Pakistani brand for '{item['generic']}'" for item in found_brands])
            brand_mapping_context = f"\n\n[IMPORTANT CLINICAL MAPPING: {brand_info}. Use the generic name's data to answer.]"

        # 4. Retrieve Context
        retrieved_chunks = retrieve_relevant_chunks(db=db, query=search_query, top_k=3)
        
        if not retrieved_chunks:
            context_text = "No specific clinical context found in the database."
            sources = []
        else:
            context_text = "\n\n".join([f"Source: {chunk['source']}\n{chunk['content']}" for chunk in retrieved_chunks])
            sources = list(set([chunk['source'] for chunk in retrieved_chunks]))

        if brand_mapping_context:
            context_text += brand_mapping_context

        # 5. Get Response from LLM
        llm_answer = await get_llm_response(
            user_message=request.query, 
            context=context_text,
            chat_history=request.chat_history
        )

        # 6. Save AI Message
        ai_msg = Message(conversation_id=conversation.id, sender="assistant", content=llm_answer)
        db.add(ai_msg)
        db.commit()

        # 7. Return Response
        return ChatResponse(
            answer=llm_answer,
            sources_used=sources,
            conversation_id=conversation.id
        )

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

# NAYA ENDPOINT: Rename Conversation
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
    
    # Title update karein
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
    
    # Messages pehle delete karein
    db.query(Message).filter(Message.conversation_id == conversation_id).delete(synchronize_session=False)
    
    # Phir conversation delete karein
    db.delete(conversation)
    db.commit()
    
    return {"message": "Conversation deleted successfully"}