from sqlalchemy import Column, Integer, String, Text, DateTime
from sqlalchemy.sql import func

from backend.app.db.base import Base


class Medicine(Base):
    __tablename__ = "medicines"

    id = Column(Integer, primary_key=True, index=True)

    source = Column(String(50), nullable=False)
    external_id = Column(String(150), nullable=True, index=True)

    brand_name = Column(String(255), nullable=True, index=True)
    generic_name = Column(String(255), nullable=True, index=True)

    active_ingredients = Column(Text, nullable=True)
    
    dosage_form = Column(String(150), nullable=True)
    route = Column(String(150), nullable=True)
    manufacturer = Column(String(255), nullable=True)

    product_ndc = Column(String(100), nullable=True)
    label_text = Column(Text, nullable=True)

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )