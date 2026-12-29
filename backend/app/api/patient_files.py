from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, selectinload

from backend.app.db.session import get_db
from backend.app.models.user import User
from backend.app.models.patient_file import (
    PatientFile,
    PatientVital,
    PatientDailyEntry,
    PatientMedicationOrder,
)
from backend.app.api.dependencies import get_current_user

router = APIRouter(prefix="/patients", tags=["Patient Files & Inpatient Chart"])


def _get_role(user: User) -> str:
    if getattr(user, "role", None) is None:
        return ""
    return getattr(user.role, "name", str(user.role))


# ---------------- Schemas ----------------
class CreatePatientIn(BaseModel):
    mrn: str = Field(..., min_length=1, max_length=64)
    full_name: str = Field(..., min_length=1, max_length=150)
    age: Optional[int] = None
    gender: Optional[str] = None
    bed_ward: Optional[str] = None
    primary_diagnosis: str = Field(..., min_length=1, max_length=255)
    allergies: Optional[str] = "NKDA"
    file_type: str = "inpatient"   # inpatient | surgical


class VitalIn(BaseModel):
    phase: str = "Daily"           # Daily | Pre-op | Intra-op | Post-op | Follow-up
    bp: Optional[str] = None
    heart_rate: Optional[int] = None
    temperature: Optional[float] = None
    spo2: Optional[int] = None
    resp_rate: Optional[int] = None
    blood_sugar: Optional[str] = None
    note: Optional[str] = None


class DailyEntryIn(BaseModel):
    section: str = "Daily"         # Daily | Pre-op | Intra-op | Post-op | Discharge | Follow-up
    summary: str = Field(..., min_length=1)
    lab_notes: Optional[str] = None


class MedicationOrderIn(BaseModel):
    section: str = "Daily"
    medicine_name: str = Field(..., min_length=1, max_length=200)
    dose: str = Field(..., min_length=1, max_length=100)
    route: str = Field(..., min_length=1, max_length=50)
    frequency: str = Field(..., min_length=1, max_length=80)
    duration_days: Optional[int] = None
    is_therapy_change: bool = False
    previous_therapy: Optional[str] = None
    change_reason: Optional[str] = None


class PharmacistConfirmIn(BaseModel):
    status: str = Field(..., pattern="^(approved|rejected|out_of_stock)$")
    note: Optional[str] = ""


class DischargeIn(BaseModel):
    discharge_summary: str = Field(..., min_length=1)
    follow_up_date: Optional[str] = None


# ---------------- Serializer ----------------
def _serialize_patient(p: PatientFile, include_details: bool = False) -> dict:
    data = {
        "id": p.id,
        "mrn": p.mrn,
        "full_name": p.full_name,
        "age": p.age,
        "gender": p.gender,
        "bed_ward": p.bed_ward,
        "primary_diagnosis": p.primary_diagnosis,
        "allergies": p.allergies,
        "file_type": p.file_type,
        "status": p.status,
        "admitted_at": p.admitted_at.isoformat() if p.admitted_at else None,
        "discharged_at": p.discharged_at.isoformat() if p.discharged_at else None,
        "discharge_summary": p.discharge_summary,
        "follow_up_date": p.follow_up_date,
    }
    if include_details:
        data["vitals"] = [
            {
                "id": v.id,
                "phase": v.phase,
                "bp": v.bp,
                "heart_rate": v.heart_rate,
                "temperature": v.temperature,
                "spo2": v.spo2,
                "resp_rate": v.resp_rate,
                "blood_sugar": v.blood_sugar,
                "note": v.note,
                "recorded_at": v.recorded_at.isoformat() if v.recorded_at else None,
            }
            for v in sorted(p.vitals, key=lambda x: x.id, reverse=True)
        ]
        data["entries"] = [
            {
                "id": e.id,
                "section": e.section,
                "summary": e.summary,
                "lab_notes": e.lab_notes,
                "created_by_role": e.created_by_role,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in sorted(p.entries, key=lambda x: x.id, reverse=True)
        ]
        data["medications"] = [
            {
                "id": m.id,
                "section": m.section,
                "medicine_name": m.medicine_name,
                "dose": m.dose,
                "route": m.route,
                "frequency": m.frequency,
                "duration_days": m.duration_days,
                "is_therapy_change": m.is_therapy_change,
                "previous_therapy": m.previous_therapy,
                "change_reason": m.change_reason,
                "pharmacist_status": m.pharmacist_status,
                "pharmacist_note": m.pharmacist_note,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in sorted(p.prescriptions, key=lambda x: x.id, reverse=True)
        ]
    return data


# ---------------- Endpoints ----------------
@router.post("")
def create_patient_file(
    payload: CreatePatientIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    role = _get_role(current_user)
    if role not in ("Doctor", "Admin", "Pharmacist"):
        raise HTTPException(status_code=403, detail="Only Doctor, Pharmacist, or Admin can open a patient file.")

    existing = db.query(PatientFile).filter(PatientFile.mrn == payload.mrn.strip()).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"Patient file with MRN '{payload.mrn}' already exists.")

    p = PatientFile(
        mrn=payload.mrn.strip(),
        full_name=payload.full_name.strip(),
        age=payload.age,
        gender=payload.gender,
        bed_ward=payload.bed_ward,
        primary_diagnosis=payload.primary_diagnosis.strip(),
        allergies=payload.allergies or "NKDA",
        file_type=payload.file_type,
        status="admitted",
        created_by_id=current_user.id,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return {"message": "Patient file created.", "patient": _serialize_patient(p, False)}


@router.get("")
def list_patient_files(
    search: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(PatientFile).order_by(PatientFile.updated_at.desc())
    if status:
        q = q.filter(PatientFile.status == status)
    rows = q.all()
    if search:
        s = search.lower()
        rows = [r for r in rows if s in r.mrn.lower() or s in r.full_name.lower() or s in r.primary_diagnosis.lower()]
    return [_serialize_patient(r, False) for r in rows]


@router.get("/{patient_id}")
def get_patient_file(
    patient_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    p = (
        db.query(PatientFile)
        .options(
            selectinload(PatientFile.vitals),
            selectinload(PatientFile.entries),
            selectinload(PatientFile.prescriptions),
        )
        .filter(PatientFile.id == patient_id)
        .first()
    )
    if not p:
        raise HTTPException(status_code=404, detail="Patient file not found.")
    return _serialize_patient(p, True)


@router.post("/{patient_id}/vitals")
def add_vital(
    patient_id: int,
    payload: VitalIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    p = db.query(PatientFile).filter(PatientFile.id == patient_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Patient file not found.")
    v = PatientVital(
        patient_id=p.id,
        phase=payload.phase,
        bp=payload.bp,
        heart_rate=payload.heart_rate,
        temperature=payload.temperature,
        spo2=payload.spo2,
        resp_rate=payload.resp_rate,
        blood_sugar=payload.blood_sugar,
        note=payload.note,
        recorded_by_id=current_user.id,
    )
    db.add(v)
    db.commit()
    return {"message": "Vitals recorded."}


@router.post("/{patient_id}/entries")
def add_daily_entry(
    patient_id: int,
    payload: DailyEntryIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    p = db.query(PatientFile).filter(PatientFile.id == patient_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Patient file not found.")
    e = PatientDailyEntry(
        patient_id=p.id,
        section=payload.section,
        summary=payload.summary.strip(),
        lab_notes=payload.lab_notes,
        created_by_id=current_user.id,
        created_by_role=_get_role(current_user) or "Clinician",
    )
    db.add(e)
    db.commit()
    return {"message": f"{payload.section} note added to patient file."}


@router.post("/{patient_id}/medications")
def add_medication_order(
    patient_id: int,
    payload: MedicationOrderIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    role = _get_role(current_user)
    if role not in ("Doctor", "Admin"):
        raise HTTPException(status_code=403, detail="Only Doctor can add or change patient medications.")

    p = db.query(PatientFile).filter(PatientFile.id == patient_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Patient file not found.")

    m = PatientMedicationOrder(
        patient_id=p.id,
        section=payload.section,
        medicine_name=payload.medicine_name.strip(),
        dose=payload.dose.strip(),
        route=payload.route.strip(),
        frequency=payload.frequency.strip(),
        duration_days=payload.duration_days,
        is_therapy_change=payload.is_therapy_change,
        previous_therapy=payload.previous_therapy,
        change_reason=payload.change_reason,
        pharmacist_status="pending_pharmacist",
        ordered_by_id=current_user.id,
    )
    db.add(m)
    db.commit()
    return {"message": "Medication sent to Pharmacist for confirmation."}


@router.post("/medications/{med_id}/confirm")
def pharmacist_confirm_medication(
    med_id: int,
    payload: PharmacistConfirmIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    role = _get_role(current_user)
    if role not in ("Pharmacist", "Admin"):
        raise HTTPException(status_code=403, detail="Only Pharmacist can confirm or flag stock-out.")

    m = db.query(PatientMedicationOrder).filter(PatientMedicationOrder.id == med_id).first()
    if not m:
        raise HTTPException(status_code=404, detail="Medication order not found.")

    m.pharmacist_status = payload.status
    m.pharmacist_note = payload.note or ""
    m.reviewed_by_id = current_user.id
    db.commit()
    return {"message": f"Medication marked as '{payload.status}'."}


@router.post("/{patient_id}/discharge")
def discharge_patient(
    patient_id: int,
    payload: DischargeIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    role = _get_role(current_user)
    if role not in ("Doctor", "Admin"):
        raise HTTPException(status_code=403, detail="Only Doctor can discharge a patient.")

    p = db.query(PatientFile).filter(PatientFile.id == patient_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Patient file not found.")

    p.status = "discharged"
    p.discharged_at = datetime.now(timezone.utc)
    p.discharge_summary = payload.discharge_summary.strip()
    p.follow_up_date = payload.follow_up_date
    db.commit()
    return {"message": "Patient discharged. History saved for future follow-up."}