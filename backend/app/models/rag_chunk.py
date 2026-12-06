
from sqlalchemy import Column, Integer, String, Text, DateTime, JSON
from sqlalchemy.sql import func
from pgvector.sqlalchemy import Vector

from backend.app.db.base import Base

class RAGChunk(Base):
    __tablename__ = "rag_chunks"

    id = Column(Integer, primary_key=True, index=True)

    source = Column(String(50), nullable=False)
    external_id = Column(String(150), nullable=True)
    title = Column(String(500), nullable=True)

    content = Column(Text, nullable=False)
    chunk_index = Column(Integer, nullable=False)

    embedding = Column(Vector(384), nullable=False)

    metadata_ = Column(JSON, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )