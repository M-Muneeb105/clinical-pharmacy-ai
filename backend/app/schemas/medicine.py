
from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional


# Medicine Search Request
class MedicineSearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=255)


# Medicine Response
class MedicineResponse(BaseModel):
    id: int
    source: str
    external_id: Optional[str] = None
    brand_name: Optional[str] = None
    generic_name: Optional[str] = None
    active_ingredients: Optional[str] = None
    dosage_form: Optional[str] = None
    route: Optional[str] = None
    manufacturer: Optional[str] = None
    product_ndc: Optional[str] = None
    label_text: Optional[str] = None
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# Medicine Search Results
class MedicineSearchResponse(BaseModel):
    total: int
    results: list[MedicineResponse]
