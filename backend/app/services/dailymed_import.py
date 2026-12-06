
from backend.app.db.session import SessionLocal
from backend.app.models.medicine import Medicine
from backend.app.integrations.dailymed import extract_medicine_data


def import_medicine_from_dailymed(setid: str):
    """
    Extract medicine data from DailyMed and save it in PostgreSQL.
    Prevent duplicate records using external_id.
    """

    # Step 1: Extract medicine information
    medicine_data = extract_medicine_data(setid)

    if not medicine_data:
        print("FAILED: Medicine extraction unsuccessful.")
        return None

    db = SessionLocal()

    try:
        # Step 2: Check existing medicine
        existing_medicine = (
            db.query(Medicine)
            .filter(Medicine.external_id == setid)
            .first()
        )

        # Step 3: Map actual DailyMed fields
        fields = {
            "source": medicine_data.get("source"),
            "external_id": medicine_data.get("external_id"),
            "brand_name": medicine_data.get("brand_name"),
            "generic_name": medicine_data.get("generic_name"),
            "active_ingredients": medicine_data.get("active_ingredients"),
            "dosage_form": medicine_data.get("dosage_form"),
            "route": medicine_data.get("route"),
            "manufacturer": medicine_data.get("manufacturer"),
            "product_ndc": medicine_data.get("product_ndc"),
            "label_text": medicine_data.get("label_text")
        }

        # Step 4: Update existing record or insert new record
        if existing_medicine:
            for field, value in fields.items():
                setattr(existing_medicine, field, value)

            print("Medicine already exists. Record updated.")

        else:
            new_medicine = Medicine(**fields)
            db.add(new_medicine)

            print("New medicine record added.")

        # Step 5: Save transaction
        db.commit()

        # Step 6: Verify saved record
        saved_medicine = (
            db.query(Medicine)
            .filter(Medicine.external_id == setid)
            .first()
        )

      
        if saved_medicine:
            print("SUCCESS: Medicine saved in PostgreSQL!")
            print("ID:", saved_medicine.id)
            print("Brand:", saved_medicine.brand_name)
            print("Generic:", saved_medicine.generic_name)

            return {
                "id": saved_medicine.id,
                "brand_name": saved_medicine.brand_name,
                "generic_name": saved_medicine.generic_name,
                "external_id": saved_medicine.external_id
            }


    except Exception as error:
        db.rollback()
        print("DATABASE IMPORT FAILED:", type(error).__name__)
        return None

    finally:
        db.close()
