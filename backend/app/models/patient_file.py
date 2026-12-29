from sqlalchemy import (
    Column, Integer, String, Text, Boolean, DateTime, ForeignKey, Float
)
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from backend.app.db.base import Base


class PatientFile(Base):
    """
    Master Inpatient / Surgical / Follow-up Patient File.
    Tracks admission -> daily progress -> discharge -> 5/10-day follow-up.
    """
    __tablename__ = "patient_files"

    id = Column(Integer, primary_key=True, index=True)
    mrn = Column(String(64), unique=True, nullable=False, index=True)   # e.g. "PT-2026-101"
    full_name = Column(String(150), nullable=False)
    age = Column(Integer, nullable=True)
    gender = Column(String(20), nullable=True)
    bed_ward = Column(String(80), nullable=True)                        # e.g. "Ward 4 • Bed 12"
    primary_diagnosis = Column(String(255), nullable=False)
    allergies = Column(String(255), default="NKDA")

    # 'inpatient' | 'surgical' | 'discharged' | 'follow_up'
    file_type = Column(String(30), default="inpatient", index=True)
    status = Column(String(30), default="admitted", index=True)         # 'admitted' | 'discharged' | 'follow_up'

    admitted_at = Column(DateTime(timezone=True), server_default=func.now())
    discharged_at = Column(DateTime(timezone=True), nullable=True)
    discharge_summary = Column(Text, nullable=True)
    follow_up_date = Column(String(40), nullable=True)                  # e.g. "2027-01-05"

    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    vitals = relationship("PatientVital", back_populates="patient", cascade="all, delete-orphan")
    entries = relationship("PatientDailyEntry", back_populates="patient", cascade="all, delete-orphan")
    prescriptions = relationship("PatientMedicationOrder", back_populates="patient", cascade="all, delete-orphan")


class PatientVital(Base):
    """
    Daily Vitals Monitoring (BP, Pulse, Temp, SpO2, RR, Blood Sugar).
    """
    __tablename__ = "patient_vitals"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patient_files.id", ondelete="CASCADE"), nullable=False, index=True)
    phase = Column(String(20), default="Daily")                         # 'Daily' | 'Pre-op' | 'Intra-op' | 'Post-op' | 'Follow-up'

    bp = Column(String(30), nullable=True)                              # e.g. "120/80"
    heart_rate = Column(Integer, nullable=True)                         # bpm
    temperature = Column(Float, nullable=True)                          # °C or °F
    spo2 = Column(Integer, nullable=True)                               # %
    resp_rate = Column(Integer, nullable=True)                          # /min
    blood_sugar = Column(String(30), nullable=True)                     # mg/dL
    note = Column(Text, nullable=True)

    recorded_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    recorded_at = Column(DateTime(timezone=True), server_default=func.now())

    patient = relationship("PatientFile", back_populates="vitals")


class PatientDailyEntry(Base):
    """
    Daily progress notes, surgical phase notes (Pre-op / Intra-op / Post-op),
    discharge & follow-up checkups.
    """
    __tablename__ = "patient_daily_entries"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patient_files.id", ondelete="CASCADE"), nullable=False, index=True)
    # 'Daily' | 'Pre-op' | 'Intra-op' | 'Post-op' | 'Discharge' | 'Follow-up'
    section = Column(String(25), nullable=False, default="Daily", index=True)
    summary = Column(Text, nullable=False)
    lab_notes = Column(Text, nullable=True)                             # SCr, eGFR, CBC, etc.

    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_by_role = Column(String(30), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    patient = relationship("PatientFile", back_populates="entries")


class PatientMedicationOrder(Base):
    """
    Medication orders tied to a Patient File with duration (e.g. 2 days, 4 days),
    therapy-change tracking (previous_therapy), and Pharmacist confirmation.
    """
    __tablename__ = "patient_medication_orders"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patient_files.id", ondelete="CASCADE"), nullable=False, index=True)
    section = Column(String(25), default="Daily")                       # 'Daily' | 'Pre-op' | 'Intra-op' | 'Post-op' | 'Follow-up'

    medicine_name = Column(String(200), nullable=False)
    dose = Column(String(100), nullable=False)
    route = Column(String(50), nullable=False)
    frequency = Column(String(80), nullable=False)
    duration_days = Column(Integer, nullable=True)                      # e.g. 2, 4, 7

    is_therapy_change = Column(Boolean, default=False)
    previous_therapy = Column(String(255), nullable=True)               # e.g. "Ceftriaxone 1g IV BD"
    change_reason = Column(Text, nullable=True)

    # 'pending_pharmacist' | 'approved' | 'rejected' | 'out_of_stock'
    pharmacist_status = Column(String(30), default="pending_pharmacist", index=True)
    pharmacist_note = Column(Text, nullable=True)

    ordered_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    reviewed_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    patient = relationship("PatientFile", back_populates="prescriptions")