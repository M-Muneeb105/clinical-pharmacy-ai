import time
from backend.app.db.session import SessionLocal
from backend.app.integrations.openfda import extract_openfda_medicine
from backend.app.rag.ingestion import ingest_text_document
from backend.app.integrations.drap import DRAP_BRAND_MAPPING

def seed_database():
    db = SessionLocal()
    
    # 1. Extract all unique generic names from DRAP mapping
    raw_generics = set(DRAP_BRAND_MAPPING.values())
    
    # 2. Clean up generic names (OpenFDA usually works best with primary ingredient)
    # e.g., "amoxicillin + clavulanic acid" -> "amoxicillin"
    target_drugs = set()
    for drug in raw_generics:
        # Remove percentages, special characters, and take the first ingredient if it's a combination
        primary_drug = drug.split("+")[0].split("%")[0].strip().lower()
        target_drugs.add(primary_drug)

    print(f"Found {len(target_drugs)} unique generic drugs to ingest from DRAP mapping.")
    print("Starting bulk ingestion. This may take a few minutes due to API rate limits...\n")

    success_count = 0
    fail_count = 0

    for i, drug in enumerate(sorted(target_drugs), 1):
        print(f"[{i}/{len(target_drugs)}] Fetching {drug} from OpenFDA...")
        try:
            # Fetch from API
            data = extract_openfda_medicine(drug)
            
            if data and data.get("label_text"):
                print(f"  -> Data found. Ingesting...")
                
                # Ingest into RAG Database
                chunks_saved = ingest_text_document(
                    db=db,
                    text=data["label_text"],
                    source="OpenFDA",
                    external_id=data.get("external_id"),
                    title=data.get("brand_name", drug),
                    metadata={"generic_name": data.get("generic_name"), "route": data.get("route")}
                )
                print(f"  -> SUCCESS: Saved {chunks_saved} chunks for {drug}.")
                success_count += 1
            else:
                print(f"  -> WARNING: No valid label text found for {drug}.")
                fail_count += 1
                
        except Exception as e:
            print(f"  -> ERROR processing {drug}: {str(e)}")
            fail_count += 1

        # Sleep to avoid OpenFDA rate limiting (HTTP 429)
        time.sleep(1.5)

    db.close()
    print(f"\nDatabase seeding complete! Successful: {success_count}, Failed/Skipped: {fail_count}")

if __name__ == "__main__":
    seed_database()