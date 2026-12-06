from backend.app.db.session import engine
from backend.app.db.base import Base

# Saare models import karein
from backend.app.models.user import User
from backend.app.models.role import Role
from backend.app.models.medicine import Medicine
from backend.app.models.prescription import Prescription
from backend.app.models.conversation import Conversation
from backend.app.models.message import Message
from backend.app.models.rag_chunk import RAGChunk

print("Creating missing database tables...")
Base.metadata.create_all(bind=engine)
print("Tables created successfully!")