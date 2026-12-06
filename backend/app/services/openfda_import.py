
from backend.app.db.session import SessionLocal
from backend.app.models.medicine import Medicine
from backend.app.integrations.openfda import extract_openfda_medicine


def import_medicine_from_openfda(drug_name: str):
    """
    Extract medicine from openFDA and save it in PostgreSQL.
    Update existing records instead of creating duplicates.
    """

    # Step 1: Get medicine data
    medicine_data = extract_openfda_medicine(drug_name)

    if not medicine_data:
        print("FAILED: Medicine extraction unsuccessful.")
        return None

    external_id = medicine_data.get("external_id")

    if not external_id:
        print("FAILED: Medicine external ID is missing.")
        return None

    db = SessionLocal()

    try:
        # Step 2: Check whether medicine already exists
        existing_medicine = (
            db.query(Medicine)
            .filter(
                Medicine.source == "openFDA",
                Medicine.external_id == external_id
            )
            .first()
        )

        # Step 3: Prepare medicine fields
        fields = {
            "source": medicine_data.get("source"),
            "external_id": external_id,
            "brand_name": medicine_data.get("brand_name"),
            "generic_name": medicine_data.get("generic_name"),
            "active_ingredients": medicine_data.get("active_ingredients"),
            "dosage_form": medicine_data.get("dosage_form"),
            "route": medicine_data.get("route"),
            "manufacturer": medicine_data.get("manufacturer"),
            "product_ndc": medicine_data.get("product_ndc"),
            "label_text": medicine_data.get("label_text")
        }

        # Step 4: Insert or update
        if existing_medicine:
            for field, value in fields.items():
                setattr(existing_medicine, field, value)

            print("Medicine already exists. Record updated.")

        else:
            new_medicine = Medicine(**fields)
            db.add(new_medicine)

            print("New openFDA medicine record added.")

        # Step 5: Save changes
        db.commit()

        # Step 6: Verify saved medicine
        saved_medicine = (
            db.query(Medicine)
            .filter(
                Medicine.source == "openFDA",
                Medicine.external_id == external_id
            )
            .first()
        )

        if saved_medicine:
            print("SUCCESS: openFDA medicine saved in PostgreSQL!")
            print("ID:", saved_medicine.id)
            print("Brand:", saved_medicine.brand_name)
            print("Generic:", saved_medicine.generic_name)

            return {
                "id": saved_medicine.id,
                "source": saved_medicine.source,
                "brand_name": saved_medicine.brand_name,
                "generic_name": saved_medicine.generic_name,
                "external_id": saved_medicine.external_id
            }

        return None

    except Exception as error:
        db.rollback()
        print("DATABASE IMPORT FAILED:", type(error).__name__)
        return None

    finally:
        db.close()
