
from backend.app.models.rag_chunk import RAGChunk
from backend.app.rag.chunking import split_text_into_chunks
from backend.app.rag.embeddings import generate_document_embedding


def ingest_text_document(
    db,
    text: str,
    source: str,
    external_id: str = None,
    title: str = None,
    metadata: dict = None
):
    try:
        chunks = split_text_into_chunks(text)

        if not chunks:
            return 0

        # Remove previous chunks of the same document
        if external_id:
            db.query(RAGChunk).filter(
                RAGChunk.source == source,
                RAGChunk.external_id == external_id
            ).delete(synchronize_session=False)

        records = []

        for index, chunk in enumerate(chunks):

            embedding = generate_document_embedding(chunk)

            record = RAGChunk(
                source=source,
                external_id=external_id,
                title=title,
                content=chunk,
                chunk_index=index,
                embedding=embedding,
                metadata_=metadata or {}
            )

            records.append(record)

        db.add_all(records)
        db.commit()

        print(f"SUCCESS: {len(records)} chunks saved!")

        return len(records)

    except Exception:
        db.rollback()
        raise
