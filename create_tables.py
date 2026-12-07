from backend.app.db.session import engine, SessionLocal
from backend.app.db.base import Base
from sqlalchemy import text

# Saare models import karein
from backend.app.models.user import User
from backend.app.models.role import Role
from backend.app.models.medicine import Medicine
from backend.app.models.prescription import Prescription
from backend.app.models.conversation import Conversation
from backend.app.models.message import Message
from backend.app.models.rag_chunk import RAGChunk

print("Enabling pgvector extension in Database...")
with engine.connect() as conn:
    conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector;"))
    conn.commit()

print("Creating missing database tables...")
Base.metadata.create_all(bind=engine)

print("Inserting default roles...")
db = SessionLocal()
roles_to_create = ["Admin", "Doctor", "Pharmacist", "Pharm-D Student", "Nurse"]

for role_name in roles_to_create:
    existing_role = db.query(Role).filter(Role.name == role_name).first()
    if not existing_role:
        new_role = Role(name=role_name, description=f"Default {role_name} role")
        db.add(new_role)

db.commit()
db.close()

print("Tables and Roles created successfully!")