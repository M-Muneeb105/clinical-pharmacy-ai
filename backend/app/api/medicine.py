
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import or_

from backend.app.db.session import get_db
from backend.app.api.dependencies import require_role
from backend.app.models.medicine import Medicine
from backend.app.schemas.medicine import (
    MedicineSearchRequest,
    MedicineSearchResponse
)

router = APIRouter(
    prefix="/medicines",
    tags=["Medicine Search"]
)


@router.post(
    "/search",
    response_model=MedicineSearchResponse
)
def search_medicines(
    request: MedicineSearchRequest,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_role(
            "Admin",
            "Doctor",
            "Pharmacist",
            "Pharm-D Student"
        )
    )
):

    search_term = request.query.strip()

    results = db.query(Medicine).filter(
        or_(
            Medicine.generic_name.ilike(f"%{search_term}%"),
            Medicine.brand_name.ilike(f"%{search_term}%"),
            Medicine.active_ingredients.ilike(
                f"%{search_term}%"
            )
        )
    ).order_by(
        Medicine.generic_name.asc()
    ).limit(25).all()

    return {
        "total": len(results),
        "results": results
    }
