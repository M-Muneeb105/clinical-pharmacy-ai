import time
from backend.app.db.session import SessionLocal
from backend.app.integrations.drap import DRAP_BRAND_MAPPING
from backend.app.integrations.openfda import extract_openfda_medicine
from backend.app.models.rag_chunk import RAGChunk
from backend.app.rag.ingestion import ingest_text_document


def _load_existing_openfda_records(db):
    existing_ext_ids = {
        str(row[0]).strip()
        for row in db.query(RAGChunk.external_id)
        .filter(RAGChunk.source == "OpenFDA", RAGChunk.external_id.isnot(None))
        .distinct()
        .all()
        if str(row[0]).strip()
    }
    existing_titles = {
        str(row[0]).strip().lower()
        for row in db.query(RAGChunk.title)
        .filter(RAGChunk.source == "OpenFDA", RAGChunk.title.isnot(None))
        .distinct()
        .all()
        if str(row[0]).strip()
    }
    existing_seed_drugs = set()
    meta_rows = (
        db.query(RAGChunk.metadata_)
        .filter(RAGChunk.source == "OpenFDA", RAGChunk.chunk_index == 0)
        .all()
    )
    for (meta,) in meta_rows:
        if isinstance(meta, dict):
            seed_drug = meta.get("seed_drug")
            if isinstance(seed_drug, str) and seed_drug.strip():
                existing_seed_drugs.add(seed_drug.strip().lower())

    return existing_ext_ids, existing_titles, existing_seed_drugs


def _is_quota_error(err: Exception) -> bool:
    text = str(err).lower()
    return (
        "429" in text
        or "resource_exhausted" in text
        or "quota" in text
        or "rate limit" in text
    )


def seed_database():
    db = SessionLocal()

    try:
        # 1. Load already-saved OpenFDA records (0 Gemini quota used)
        existing_ext_ids, existing_titles, existing_seed_drugs = (
            _load_existing_openfda_records(db)
        )
        print(
            f"Already in DB (OpenFDA): {len(existing_ext_ids)} external_ids, "
            f"{len(existing_titles)} titles, {len(existing_seed_drugs)} seed_drugs."
        )

        # 2. Extract unique primary generic names from DRAP mapping
        raw_generics = set(DRAP_BRAND_MAPPING.values())
        target_drugs = set()
        for drug in raw_generics:
            primary_drug = drug.split("+")[0].split("%")[0].strip().lower()
            if primary_drug:
                target_drugs.add(primary_drug)

        print(f"Found {len(target_drugs)} unique generic drugs in DRAP mapping.")
        print("Starting safe ingestion (existing docs will be skipped)...\n")

        success_count = 0
        skipped_count = 0
        fail_count = 0
        total_chunks_saved = 0
        quota_stopped = False

        for i, drug in enumerate(sorted(target_drugs), 1):
            # Fast skip if already tagged by a previous safe run
            if drug in existing_seed_drugs:
                print(f"[{i}/{len(target_drugs)}] SKIP (already seeded): {drug}")
                skipped_count += 1
                continue

            print(f"[{i}/{len(target_drugs)}] Fetching {drug} from OpenFDA...")
            stage = "openfda"
            try:
                data = extract_openfda_medicine(drug)

                if not data or not data.get("label_text"):
                    print(f"  -> WARNING: No valid label text found for {drug}.")
                    fail_count += 1
                    time.sleep(1.5)
                    continue

                ext_id = str(data.get("external_id") or "").strip()
                brand_title = str(data.get("brand_name") or drug).strip()
                title_key = brand_title.lower()

                # Exact skip check BEFORE calling Gemini embeddings
                if ext_id and ext_id in existing_ext_ids:
                    print(
                        f"  -> SKIP (already in DB, external_id={ext_id}): {drug}"
                    )
                    skipped_count += 1
                    time.sleep(1.5)
                    continue
                if not ext_id and title_key in existing_titles:
                    print(
                        f"  -> SKIP (already in DB, title={brand_title}): {drug}"
                    )
                    skipped_count += 1
                    time.sleep(1.5)
                    continue

                stage = "ingest"
                print(f"  -> New document found. Ingesting '{brand_title}'...")
                chunks_saved = ingest_text_document(
                    db=db,
                    text=data["label_text"],
                    source="OpenFDA",
                    external_id=ext_id or None,
                    title=brand_title,
                    metadata={
                        "generic_name": data.get("generic_name"),
                        "route": data.get("route"),
                        "seed_drug": drug,
                    },
                )
                print(f"  -> SUCCESS: Saved {chunks_saved} chunks for {drug}.")
                success_count += 1
                total_chunks_saved += chunks_saved

                # Prevent duplicate embeddings inside the same run
                if ext_id:
                    existing_ext_ids.add(ext_id)
                existing_titles.add(title_key)
                existing_seed_drugs.add(drug)

            except Exception as e:
                db.rollback()
                print(f"  -> ERROR ({stage}) processing {drug}: {str(e)}")
                fail_count += 1

                if stage == "ingest" and _is_quota_error(e):
                    print(
                        "\nSTOPPED EARLY: Embedding quota/rate limit (429) hit. "
                        "Run this script again after quota resets — saved docs will be skipped."
                    )
                    quota_stopped = True
                    break

                if stage == "openfda" and _is_quota_error(e):
                    print("  -> OpenFDA rate limit hit; waiting 5s before next drug...")
                    time.sleep(5.0)
                    continue

            time.sleep(1.5)

        status = "Stopped early (quota limit)" if quota_stopped else "Complete"
        print(
            f"\nDatabase seeding {status}! "
            f"New saved: {success_count} ({total_chunks_saved} chunks), "
            f"Skipped (existing): {skipped_count}, Failed: {fail_count}"
        )
    finally:
        db.close()


if __name__ == "__main__":
    seed_database()