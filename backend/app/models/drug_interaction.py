from sqlalchemy import Column, Integer, String, Text, ForeignKey, DateTime
from sqlalchemy.sql import func

from backend.app.db.base import Base


class DrugInteraction(Base):
    __tablename__ = "drug_interactions"

    id = Column(Integer, primary_key=True, index=True)

    medicine_a_id = Column(
        Integer, ForeignKey("medicines.id"), nullable=False
    )

    medicine_b_id = Column(
        Integer, ForeignKey("medicines.id"), nullable=False
    )

    severity = Column(String(50), nullable=False)
    description = Column(Text, nullable=False)
    clinical_effect = Column(Text, nullable=True)
    management = Column(Text, nullable=True)

    source = Column(String(100), nullable=True)
    evidence = Column(Text, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )