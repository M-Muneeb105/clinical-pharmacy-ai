from sqlalchemy import (
    Column, Integer, String, Text, Boolean, DateTime, ForeignKey
)
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from backend.app.db.base import Base


class WorkflowPrescription(Base):
    """
    Main closed-loop prescription record:
    Doctor -> Pharmacist -> Nurse -> Completed
    """
    __tablename__ = "workflow_prescriptions"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(String(64), nullable=False, index=True)      # e.g. "PT-104 • Bed 12"
    diagnosis = Column(String(255), nullable=False)
    clinical_phase = Column(String(32), default="Indoor")         # Pre-op / Intra-op / Post-op / Indoor
    notes = Column(Text, nullable=True)

    # 'pending_pharmacist' | 'returned_to_doctor' | 'approved_for_nurse' | 'partially_administered' | 'completed'
    status = Column(String(40), nullable=False, default="pending_pharmacist", index=True)
    version = Column(Integer, default=1)

    doctor_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    pharmacist_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    nurse_id = Column(Integer, ForeignKey("users.id"), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    completed_at = Column(DateTime(timezone=True), nullable=True)

    items = relationship("PrescriptionItem", back_populates="prescription", cascade="all, delete-orphan")
    reviews = relationship("PrescriptionReview", back_populates="prescription", cascade="all, delete-orphan")


class PrescriptionItem(Base):
    """
    Option B: Har alag medicine row (taake Nurse per-medicine checkbox mark kar sake).
    """
    __tablename__ = "prescription_items"

    id = Column(Integer, primary_key=True, index=True)
    prescription_id = Column(Integer, ForeignKey("workflow_prescriptions.id", ondelete="CASCADE"), nullable=False, index=True)

    medicine_name = Column(String(200), nullable=False, index=True)
    dose = Column(String(100), nullable=False)
    route = Column(String(50), nullable=False)
    frequency = Column(String(80), nullable=False)
    duration = Column(String(80), nullable=True)

    is_administered = Column(Boolean, default=False, index=True)
    administered_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    administered_at = Column(DateTime(timezone=True), nullable=True)
    nurse_note = Column(Text, nullable=True)

    prescription = relationship("WorkflowPrescription", back_populates="items")


class PrescriptionReview(Base):
    """
    Pharmacist error flags, suggestions, aur Doctor revisions (Error History).
    """
    __tablename__ = "prescription_reviews"

    id = Column(Integer, primary_key=True, index=True)
    prescription_id = Column(Integer, ForeignKey("workflow_prescriptions.id", ondelete="CASCADE"), nullable=False, index=True)
    reviewer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    reviewer_role = Column(String(30), nullable=False)            # "Pharmacist" or "Doctor"

    action = Column(String(40), nullable=False, index=True)       # 'returned_with_error' | 'approved' | 'doctor_resubmitted'
    version = Column(Integer, default=1)

    flagged_medicine = Column(String(200), nullable=True, index=True)
    error_category = Column(String(100), nullable=True)
    original_entry = Column(Text, nullable=True)
    suggestion = Column(Text, nullable=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    prescription = relationship("WorkflowPrescription", back_populates="reviews")


class UserNotification(Base):
    """
    Role-based live notifications with Read/Unread saved in DB.
    """
    __tablename__ = "user_notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    prescription_id = Column(Integer, ForeignKey("workflow_prescriptions.id", ondelete="CASCADE"), nullable=True)

    notif_type = Column(String(20), nullable=False, default="info")   # 'success' | 'error' | 'info'
    title = Column(String(150), nullable=False)
    message = Column(Text, nullable=False)

    is_read = Column(Boolean, default=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())