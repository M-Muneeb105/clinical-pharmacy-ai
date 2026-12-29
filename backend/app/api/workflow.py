from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from backend.app.db.session import get_db
from backend.app.models.user import User
from backend.app.models.workflow import (
    WorkflowPrescription,
    PrescriptionItem,
    PrescriptionReview,
    UserNotification,
)
from backend.app.api.dependencies import get_current_user

router = APIRouter(prefix="/workflow", tags=["Closed-Loop Workflow"])


# ---------------- Pydantic Schemas ----------------
class MedicineItemIn(BaseModel):
    medicine_name: str = Field(..., min_length=1, max_length=200)
    dose: str = Field(..., min_length=1, max_length=100)
    route: str = Field(..., min_length=1, max_length=50)
    frequency: str = Field(..., min_length=1, max_length=80)
    duration: Optional[str] = Field(None, max_length=80)


class CreatePrescriptionIn(BaseModel):
    case_id: str = Field(..., min_length=1, max_length=64)
    diagnosis: str = Field(..., min_length=1, max_length=255)
    clinical_phase: str = Field("Indoor", max_length=32)
    notes: Optional[str] = None
    items: List[MedicineItemIn] = Field(..., min_length=1)


class ResubmitPrescriptionIn(BaseModel):
    diagnosis: Optional[str] = Field(None, max_length=255)
    clinical_phase: Optional[str] = Field(None, max_length=32)
    notes: Optional[str] = None
    revision_note: str = Field(..., min_length=1)
    items: List[MedicineItemIn] = Field(..., min_length=1)


class PharmacistReturnIn(BaseModel):
    flagged_medicine: Optional[str] = Field(None, max_length=200)
    error_category: str = Field(..., min_length=1, max_length=100)
    original_entry: Optional[str] = None
    suggestion: str = Field(..., min_length=1)


class PharmacistApproveIn(BaseModel):
    note: Optional[str] = "All medications verified and safe to administer."


class NurseAdministerIn(BaseModel):
    nurse_note: Optional[str] = None


class NurseUnavailableIn(BaseModel):
    note: Optional[str] = "Medicine currently out of stock / unavailable in ward."


# ---------------- Helper Functions ----------------
def _get_role_name(user: User) -> str:
    if getattr(user, "role", None) is None:
        return ""
    return getattr(user.role, "name", str(user.role))


def _notify_role(
    db: Session,
    role_name: str,
    title: str,
    message: str,
    notif_type: str = "info",
    prescription_id: Optional[int] = None,
):
    users = db.query(User).all()
    for u in users:
        if _get_role_name(u).lower() == role_name.lower():
            db.add(
                UserNotification(
                    user_id=u.id,
                    prescription_id=prescription_id,
                    notif_type=notif_type,
                    title=title,
                    message=message,
                    is_read=False,
                )
            )


def _notify_user(
    db: Session,
    user_id: int,
    title: str,
    message: str,
    notif_type: str = "info",
    prescription_id: Optional[int] = None,
):
    db.add(
        UserNotification(
            user_id=user_id,
            prescription_id=prescription_id,
            notif_type=notif_type,
            title=title,
            message=message,
            is_read=False,
        )
    )


def _serialize_prescription(rx: WorkflowPrescription) -> dict:
    total = len(rx.items)
    given = sum(1 for i in rx.items if i.is_administered)
    return {
        "id": rx.id,
        "case_id": rx.case_id,
        "diagnosis": rx.diagnosis,
        "clinical_phase": rx.clinical_phase,
        "notes": rx.notes,
        "status": rx.status,
        "version": rx.version,
        "doctor_id": rx.doctor_id,
        "pharmacist_id": rx.pharmacist_id,
        "nurse_id": rx.nurse_id,
        "created_at": rx.created_at.isoformat() if rx.created_at else None,
        "updated_at": rx.updated_at.isoformat() if rx.updated_at else None,
        "completed_at": rx.completed_at.isoformat() if rx.completed_at else None,
        "progress": {"administered": given, "total": total},
        "items": [
            {
                "id": item.id,
                "medicine_name": item.medicine_name,
                "dose": item.dose,
                "route": item.route,
                "frequency": item.frequency,
                "duration": item.duration,
                "is_administered": item.is_administered,
                "administered_by_id": item.administered_by_id,
                "administered_at": item.administered_at.isoformat() if item.administered_at else None,
                "nurse_note": item.nurse_note,
            }
            for item in rx.items
        ],
        "reviews": [
            {
                "id": rev.id,
                "reviewer_id": rev.reviewer_id,
                "reviewer_role": rev.reviewer_role,
                "action": rev.action,
                "version": rev.version,
                "flagged_medicine": rev.flagged_medicine,
                "error_category": rev.error_category,
                "original_entry": rev.original_entry,
                "suggestion": rev.suggestion,
                "created_at": rev.created_at.isoformat() if rev.created_at else None,
            }
            for rev in sorted(rx.reviews, key=lambda r: r.id, reverse=True)
        ],
    }


def _find_past_errors(db: Session, medicine_names: List[str]) -> List[dict]:
    warnings = []
    for name in medicine_names:
        clean = name.strip()
        if not clean:
            continue
        past = (
            db.query(PrescriptionReview)
            .filter(
                PrescriptionReview.action == "returned_with_error",
                PrescriptionReview.flagged_medicine.isnot(None),
                func.lower(PrescriptionReview.flagged_medicine).contains(clean.lower()),
            )
            .order_by(PrescriptionReview.id.desc())
            .limit(3)
            .all()
        )
        for p in past:
            warnings.append(
                {
                    "medicine": p.flagged_medicine,
                    "error_category": p.error_category,
                    "suggestion": p.suggestion,
                    "created_at": p.created_at.isoformat() if p.created_at else None,
                }
            )
    return warnings


# ---------------- 1. Doctor: Create & Send to Pharmacist ----------------
@router.post("/prescriptions")
def create_prescription(
    payload: CreatePrescriptionIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    role = _get_role_name(current_user)
    if role not in ("Doctor", "Admin"):
        raise HTTPException(status_code=403, detail="Only Doctor can create prescriptions.")

    rx = WorkflowPrescription(
        case_id=payload.case_id.strip(),
        diagnosis=payload.diagnosis.strip(),
        clinical_phase=payload.clinical_phase,
        notes=payload.notes,
        status="pending_pharmacist",
        version=1,
        doctor_id=current_user.id,
    )
    db.add(rx)
    db.flush()

    med_names = []
    for item in payload.items:
        med_names.append(item.medicine_name)
        db.add(
            PrescriptionItem(
                prescription_id=rx.id,
                medicine_name=item.medicine_name.strip(),
                dose=item.dose.strip(),
                route=item.route.strip(),
                frequency=item.frequency.strip(),
                duration=item.duration.strip() if item.duration else None,
            )
        )

    _notify_role(
        db=db,
        role_name="Pharmacist",
        title=f"New Rx: {rx.case_id}",
        message=f"Dr. submitted a new prescription for '{rx.diagnosis}' ({len(payload.items)} meds).",
        notif_type="info",
        prescription_id=rx.id,
    )

    past_warnings = _find_past_errors(db, med_names)
    db.commit()
    db.refresh(rx)

    return {
        "message": "Prescription sent to Pharmacist for review.",
        "prescription": _serialize_prescription(rx),
        "past_error_warnings": past_warnings,
    }


# ---------------- 2. Doctor: Fix OR Replace Stock-Out & Resubmit ----------------
@router.put("/prescriptions/{rx_id}/resubmit")
def resubmit_prescription(
    rx_id: int,
    payload: ResubmitPrescriptionIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    role = _get_role_name(current_user)
    if role not in ("Doctor", "Admin"):
        raise HTTPException(status_code=403, detail="Only Doctor can resubmit prescriptions.")

    rx = db.query(WorkflowPrescription).filter(WorkflowPrescription.id == rx_id).first()
    if not rx:
        raise HTTPException(status_code=404, detail="Prescription not found.")
    if rx.status not in ("returned_to_doctor", "unavailable_requested"):
        raise HTTPException(
            status_code=400,
            detail="Only returned or stock-out prescriptions can be resubmitted.",
        )

    is_stock_alt = rx.status == "unavailable_requested"

    if payload.diagnosis:
        rx.diagnosis = payload.diagnosis.strip()
    if payload.clinical_phase:
        rx.clinical_phase = payload.clinical_phase
    if payload.notes is not None:
        rx.notes = payload.notes

    rx.version += 1
    rx.status = "pending_pharmacist"

    # Replace old medicine rows with corrected / alternative rows
    db.query(PrescriptionItem).filter(PrescriptionItem.prescription_id == rx.id).delete()
    for item in payload.items:
        db.add(
            PrescriptionItem(
                prescription_id=rx.id,
                medicine_name=item.medicine_name.strip(),
                dose=item.dose.strip(),
                route=item.route.strip(),
                frequency=item.frequency.strip(),
                duration=item.duration.strip() if item.duration else None,
            )
        )

    db.add(
        PrescriptionReview(
            prescription_id=rx.id,
            reviewer_id=current_user.id,
            reviewer_role="Doctor",
            action="doctor_substituted_stockout" if is_stock_alt else "doctor_resubmitted",
            version=rx.version,
            error_category="Alternative for Stock-Out" if is_stock_alt else None,
            suggestion=payload.revision_note.strip(),
        )
    )

    if is_stock_alt:
        _notify_role(
            db=db,
            role_name="Pharmacist",
            title=f"Stock-Out Alt Rx (v{rx.version}): {rx.case_id}",
            message=f"Doctor changed unavailable medicine to an alternative. Note: {payload.revision_note[:110]}",
            notif_type="warning",
            prescription_id=rx.id,
        )
    else:
        _notify_role(
            db=db,
            role_name="Pharmacist",
            title=f"Revised Rx (v{rx.version}): {rx.case_id}",
            message=f"Doctor updated and resubmitted prescription. Note: {payload.revision_note[:100]}",
            notif_type="info",
            prescription_id=rx.id,
        )

    db.commit()
    db.refresh(rx)
    return {
        "message": (
            "Alternative prescription sent to Pharmacist for verification."
            if is_stock_alt
            else "Revised prescription sent back to Pharmacist."
        ),
        "prescription": _serialize_prescription(rx),
    }


# ---------------- 3. Pharmacist: Return with Error & Suggestion ----------------
@router.post("/prescriptions/{rx_id}/return")
def return_prescription(
    rx_id: int,
    payload: PharmacistReturnIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    role = _get_role_name(current_user)
    if role not in ("Pharmacist", "Admin"):
        raise HTTPException(status_code=403, detail="Only Pharmacist can return prescriptions.")

    rx = db.query(WorkflowPrescription).filter(WorkflowPrescription.id == rx_id).first()
    if not rx:
        raise HTTPException(status_code=404, detail="Prescription not found.")
    if rx.status != "pending_pharmacist":
        raise HTTPException(status_code=400, detail="Prescription is not awaiting pharmacist review.")

    rx.status = "returned_to_doctor"
    rx.pharmacist_id = current_user.id

    db.add(
        PrescriptionReview(
            prescription_id=rx.id,
            reviewer_id=current_user.id,
            reviewer_role="Pharmacist",
            action="returned_with_error",
            version=rx.version,
            flagged_medicine=payload.flagged_medicine.strip() if payload.flagged_medicine else None,
            error_category=payload.error_category.strip(),
            original_entry=payload.original_entry,
            suggestion=payload.suggestion.strip(),
        )
    )

    _notify_user(
        db=db,
        user_id=rx.doctor_id,
        title=f"Returned: {rx.case_id} ({payload.error_category})",
        message=f"Pharmacist flagged an issue: {payload.suggestion[:120]}",
        notif_type="error",
        prescription_id=rx.id,
    )

    db.commit()
    db.refresh(rx)
    return {"message": "Prescription returned to Doctor with suggestions.", "prescription": _serialize_prescription(rx)}


# ---------------- 4. Pharmacist: Approve & Forward to Nurse ----------------
@router.post("/prescriptions/{rx_id}/approve")
def approve_prescription(
    rx_id: int,
    payload: PharmacistApproveIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    role = _get_role_name(current_user)
    if role not in ("Pharmacist", "Admin"):
        raise HTTPException(status_code=403, detail="Only Pharmacist can approve prescriptions.")

    rx = db.query(WorkflowPrescription).filter(WorkflowPrescription.id == rx_id).first()
    if not rx:
        raise HTTPException(status_code=404, detail="Prescription not found.")
    if rx.status != "pending_pharmacist":
        raise HTTPException(status_code=400, detail="Prescription is not awaiting pharmacist review.")

    rx.status = "approved_for_nurse"
    rx.pharmacist_id = current_user.id

    db.add(
        PrescriptionReview(
            prescription_id=rx.id,
            reviewer_id=current_user.id,
            reviewer_role="Pharmacist",
            action="approved",
            version=rx.version,
            suggestion=(payload.note or "Approved and forwarded to Nurse.").strip(),
        )
    )

    _notify_user(
        db=db,
        user_id=rx.doctor_id,
        title=f"Approved: {rx.case_id}",
        message="Pharmacist reviewed and approved your prescription. Forwarded to Nurse.",
        notif_type="success",
        prescription_id=rx.id,
    )
    _notify_role(
        db=db,
        role_name="Nurse",
        title=f"Ready to Administer: {rx.case_id}",
        message=f"Verified prescription for '{rx.diagnosis}' is ready for administration.",
        notif_type="success",
        prescription_id=rx.id,
    )

    db.commit()
    db.refresh(rx)
    return {"message": "Prescription approved and sent to Nurse.", "prescription": _serialize_prescription(rx)}


# ---------------- 5. Nurse: Per-Medicine Administer Checkbox ----------------
@router.post("/items/{item_id}/administer")
def mark_item_administered(
    item_id: int,
    payload: NurseAdministerIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    role = _get_role_name(current_user)
    if role not in ("Nurse", "Admin"):
        raise HTTPException(status_code=403, detail="Only Nurse can mark medications as administered.")

    item = db.query(PrescriptionItem).filter(PrescriptionItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Medication item not found.")

    rx = (
        db.query(WorkflowPrescription)
        .options(selectinload(WorkflowPrescription.items))
        .filter(WorkflowPrescription.id == item.prescription_id)
        .first()
    )
    if rx.status not in ("approved_for_nurse", "partially_administered"):
        raise HTTPException(status_code=400, detail="Prescription must be approved by Pharmacist first.")

    item.is_administered = True
    item.administered_by_id = current_user.id
    item.administered_at = datetime.now(timezone.utc)
    if payload.nurse_note:
        item.nurse_note = payload.nurse_note.strip()

    rx.nurse_id = current_user.id

    all_done = all(i.is_administered for i in rx.items)
    if all_done:
        rx.status = "completed"
        rx.completed_at = datetime.now(timezone.utc)
        _notify_user(
            db=db,
            user_id=rx.doctor_id,
            title=f"Case Completed: {rx.case_id}",
            message="Nurse has administered all prescribed medications.",
            notif_type="success",
            prescription_id=rx.id,
        )
        if rx.pharmacist_id:
            _notify_user(
                db=db,
                user_id=rx.pharmacist_id,
                title=f"Case Completed: {rx.case_id}",
                message="All medications verified by you have been administered by Nurse.",
                notif_type="success",
                prescription_id=rx.id,
            )
    else:
        rx.status = "partially_administered"

    db.commit()
    db.refresh(rx)
    return {
        "message": "All medications completed!" if all_done else f"'{item.medicine_name}' marked as given.",
        "prescription": _serialize_prescription(rx),
    }


# ---------------- 5b. Nurse: Report Medicine Unavailable / Out of Stock ----------------
@router.post("/items/{item_id}/unavailable")
def report_item_unavailable(
    item_id: int,
    payload: NurseUnavailableIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    role = _get_role_name(current_user)
    if role not in ("Nurse", "Admin"):
        raise HTTPException(status_code=403, detail="Only Nurse can report unavailable medications.")

    item = db.query(PrescriptionItem).filter(PrescriptionItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Medication item not found.")

    rx = (
        db.query(WorkflowPrescription)
        .options(selectinload(WorkflowPrescription.items))
        .filter(WorkflowPrescription.id == item.prescription_id)
        .first()
    )
    if rx.status not in ("approved_for_nurse", "partially_administered"):
        raise HTTPException(status_code=400, detail="Only approved prescriptions can be reported unavailable.")

    note_text = (payload.note or "Medicine currently out of stock / unavailable in ward.").strip()
    item.nurse_note = f"UNAVAILABLE: {note_text}"
    rx.status = "unavailable_requested"
    rx.nurse_id = current_user.id

    db.add(
        PrescriptionReview(
            prescription_id=rx.id,
            reviewer_id=current_user.id,
            reviewer_role="Nurse",
            action="unavailable_reported",
            version=rx.version,
            flagged_medicine=item.medicine_name,
            error_category="Out of Stock / Unavailable",
            original_entry=f"{item.medicine_name} {item.dose} {item.route} {item.frequency}",
            suggestion=note_text,
        )
    )

    _notify_user(
        db=db,
        user_id=rx.doctor_id,
        title=f"Stock-Out: {rx.case_id} ({item.medicine_name})",
        message=f"Nurse reported '{item.medicine_name}' is unavailable. Please prescribe an alternative. Note: {note_text[:100]}",
        notif_type="warning",
        prescription_id=rx.id,
    )

    db.commit()
    db.refresh(rx)
    return {
        "message": f"Doctor notified that '{item.medicine_name}' is unavailable.",
        "prescription": _serialize_prescription(rx),
    }


# ---------------- 6. List Prescriptions (Role-Filtered Tabs) ----------------
@router.get("/prescriptions")
def list_prescriptions(
    status: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = (
        db.query(WorkflowPrescription)
        .options(
            selectinload(WorkflowPrescription.items),
            selectinload(WorkflowPrescription.reviews),
        )
        .order_by(WorkflowPrescription.updated_at.desc())
    )
    if status:
        q = q.filter(WorkflowPrescription.status == status)
    return [_serialize_prescription(rx) for rx in q.all()]


# ---------------- 7. Error History (For All Roles + Student Read-Only) ----------------
@router.get("/error-history")
def get_error_history(
    medicine: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = (
        db.query(PrescriptionReview, WorkflowPrescription.case_id, WorkflowPrescription.diagnosis)
        .join(WorkflowPrescription, PrescriptionReview.prescription_id == WorkflowPrescription.id)
        .filter(PrescriptionReview.action == "returned_with_error")
        .order_by(PrescriptionReview.id.desc())
    )
    if medicine:
        q = q.filter(func.lower(PrescriptionReview.flagged_medicine).contains(medicine.lower()))

    rows = q.limit(100).all()
    return [
        {
            "id": rev.id,
            "prescription_id": rev.prescription_id,
            "case_id": case_id,
            "diagnosis": diagnosis,
            "flagged_medicine": rev.flagged_medicine,
            "error_category": rev.error_category,
            "original_entry": rev.original_entry,
            "suggestion": rev.suggestion,
            "version": rev.version,
            "created_at": rev.created_at.isoformat() if rev.created_at else None,
        }
        for rev, case_id, diagnosis in rows
    ]


# ---------------- 8. Live Notifications (Read / Unread) ----------------
@router.get("/notifications")
def get_notifications(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    items = (
        db.query(UserNotification)
        .filter(UserNotification.user_id == current_user.id)
        .order_by(UserNotification.id.desc())
        .limit(50)
        .all()
    )
    unread_count = sum(1 for n in items if not n.is_read)
    return {
        "unread_count": unread_count,
        "notifications": [
            {
                "id": n.id,
                "prescription_id": n.prescription_id,
                "notif_type": n.notif_type,
                "title": n.title,
                "message": n.message,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in items
        ],
    }


@router.put("/notifications/{notif_id}/read")
def mark_notification_read(
    notif_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    n = (
        db.query(UserNotification)
        .filter(UserNotification.id == notif_id, UserNotification.user_id == current_user.id)
        .first()
    )
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found.")
    n.is_read = True
    db.commit()
    return {"message": "Marked as read."}


@router.put("/notifications/read-all")
def mark_all_notifications_read(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    db.query(UserNotification).filter(
        UserNotification.user_id == current_user.id,
        UserNotification.is_read == False,
    ).update({"is_read": True})
    db.commit()
    return {"message": "All notifications marked as read."}