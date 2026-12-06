from sqlalchemy import Column, Integer, String, Text, DateTime
from sqlalchemy.sql import func

from backend.app.db.base import Base


class ClinicalCase(Base):
    __tablename__ = "clinical_cases"

    id = Column(Integer, primary_key=True, index=True)

    case_title = Column(String(255), nullable=False)

    patient_age_group = Column(String(30), nullable=True)

    patient_sex = Column(String(20), nullable=True)

    presenting_complaint = Column(Text, nullable=False)

    medical_history = Column(Text, nullable=True)

    diagnosis = Column(Text, nullable=True)

    medications = Column(Text, nullable=True)

    treatment_outcome = Column(Text, nullable=True)

    source = Column(String(100), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )