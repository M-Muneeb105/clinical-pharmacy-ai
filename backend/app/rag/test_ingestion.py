
from backend.app.db.session import SessionLocal
from backend.app.rag.ingestion import ingest_text_document

db = SessionLocal()

medical_text = """
Paracetamol is used to relieve pain and reduce fever.
It is commonly used for headaches and body aches.

Ibuprofen is a nonsteroidal anti-inflammatory drug.
It helps reduce pain, inflammation and fever.
"""

try:
    total = ingest_text_document(
        db=db,
        text=medical_text,
        source="manual_test",
        external_id="test-001",
        title="Test Medical Document",
        metadata={"category": "test"}
    )

    print("Total chunks saved:", total)

finally:
    db.close()
