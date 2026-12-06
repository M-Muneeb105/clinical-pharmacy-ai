from sqlalchemy import Column, Integer, String, Text, ForeignKey, DateTime
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from backend.app.db.base import Base

class Prescription(Base):
    __tablename__ = "prescriptions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    
    # OCR se nikla hua text yahan save hoga
    extracted_text = Column(Text, nullable=True)
    
    # Image ka path save karne ke liye (agar hum file system par save karein)
    image_path = Column(String(255), nullable=True)
    
    # Status track karne ke liye (pending, processed, failed)
    status = Column(String(50), default="pending")
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationship (User ke sath)
    user = relationship("User", back_populates="prescriptions")