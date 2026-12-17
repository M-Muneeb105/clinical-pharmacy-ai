from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional

from backend.app.db.session import get_db
from backend.app.api.dependencies import require_role
from backend.app.models.user import User
from backend.app.models.role import Role
from backend.app.models.conversation import Conversation
from backend.app.models.message import Message
from backend.app.models.prescription import Prescription

router = APIRouter(
    prefix="/admin",
    tags=["Admin Control Panel"]
)


class RoleUpdateRequest(BaseModel):
    role_name: str


class StatusUpdateRequest(BaseModel):
    is_active: bool


@router.get("/stats")
def get_system_stats(
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_role("Admin"))
):
    total_users = db.query(User).count()
    active_users = db.query(User).filter(User.is_active == True).count()
    total_conversations = db.query(Conversation).count()
    total_messages = db.query(Message).count()
    total_prescriptions = db.query(Prescription).count()

    roles = db.query(Role).all()
    role_breakdown = {}
    for r in roles:
        role_breakdown[r.name] = db.query(User).filter(User.role_id == r.id).count()

    return {
        "total_users": total_users,
        "active_users": active_users,
        "inactive_users": total_users - active_users,
        "total_conversations": total_conversations,
        "total_messages": total_messages,
        "total_prescriptions": total_prescriptions,
        "role_breakdown": role_breakdown
    }


@router.get("/roles")
def list_roles(
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_role("Admin"))
):
    roles = db.query(Role).order_by(Role.id.asc()).all()
    return [{"id": r.id, "name": r.name, "description": r.description} for r in roles]


@router.get("/users")
def list_all_users(
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_role("Admin"))
):
    users = db.query(User).order_by(User.id.asc()).all()
    result = []
    for u in users:
        chat_count = db.query(Conversation).filter(Conversation.user_id == u.id).count()
        rx_count = db.query(Prescription).filter(Prescription.user_id == u.id).count()
        result.append({
            "id": u.id,
            "username": u.username,
            "email": u.email,
            "full_name": u.full_name or "",
            "role": u.role.name if u.role else "Unassigned",
            "is_active": u.is_active,
            "created_at": u.created_at.isoformat() if u.created_at else None,
            "chat_count": chat_count,
            "rx_count": rx_count
        })
    return result


@router.put("/users/{user_id}/role")
def update_user_role(
    user_id: int,
    payload: RoleUpdateRequest,
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_role("Admin"))
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if user.id == current_admin.id and payload.role_name != "Admin":
        raise HTTPException(status_code=400, detail="You cannot remove your own Admin role")

    role = db.query(Role).filter(Role.name == payload.role_name).first()
    if not role:
        raise HTTPException(status_code=404, detail=f"Role '{payload.role_name}' not found")

    user.role_id = role.id
    db.commit()
    return {"message": f"Updated {user.username} role to {role.name}", "role": role.name}


@router.put("/users/{user_id}/status")
def update_user_status(
    user_id: int,
    payload: StatusUpdateRequest,
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_role("Admin"))
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if user.id == current_admin.id and not payload.is_active:
        raise HTTPException(status_code=400, detail="You cannot deactivate your own Admin account")

    user.is_active = payload.is_active
    db.commit()
    status_label = "Active" if user.is_active else "Inactive"
    return {"message": f"User {user.username} is now {status_label}", "is_active": user.is_active}


@router.delete("/users/{user_id}")
def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_role("Admin"))
):
    if user_id == current_admin.id:
        raise HTTPException(status_code=400, detail="You cannot delete your own Admin account")

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Delete user's messages, conversations, and prescriptions cleanly
    user_convs = db.query(Conversation).filter(Conversation.user_id == user_id).all()
    conv_ids = [c.id for c in user_convs]
    if conv_ids:
        db.query(Message).filter(Message.conversation_id.in_(conv_ids)).delete(synchronize_session=False)
        db.query(Conversation).filter(Conversation.user_id == user_id).delete(synchronize_session=False)

    db.query(Prescription).filter(Prescription.user_id == user_id).delete(synchronize_session=False)

    db.delete(user)
    db.commit()
    return {"message": f"User '{user.username}' deleted successfully"}