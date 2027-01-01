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


# System instruction so the LLM can emit UI control actions in real time
ACTION_ROUTER_INSTRUCTIONS = """
[REAL-TIME APP CONTROL MODE]
You are also the command controller for this Hospital Command Center web app.
If the user asks to OPEN a screen, FILL a form, ADD/UPDATE patient/workflow data, SEND to pharmacist/nurse, APPROVE/REJECT/SUGGEST, DISCHARGE, or CHECK workflow/patient status — regardless of spelling, Urdu, Roman Urdu, or English — append a SINGLE JSON action block at the very end of your response inside ```action ... ``` tags.

Available action types:
1. Open screen (split-screen with chat):
   ```action
   {"type": "open_screen", "screen": "workflow" | "patient_files" | "case_solver" | "chat"}