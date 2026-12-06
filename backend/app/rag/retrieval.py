
from sqlalchemy import select

from backend.app.models.rag_chunk import RAGChunk
from backend.app.rag.embeddings import generate_query_embedding


def retrieve_relevant_chunks(
    db,
    query: str,
    top_k: int = 5
):
    query_embedding = generate_query_embedding(query)

    distance = RAGChunk.embedding.cosine_distance(
        query_embedding
    )

    statement = (
        select(RAGChunk, distance.label("distance"))
        .order_by(distance)
        .limit(top_k)
    )

    results = db.execute(statement).all()

    retrieved_chunks = []

    for chunk, distance_value in results:
        retrieved_chunks.append({
            "content": chunk.content,
            "source": chunk.source,
            "title": chunk.title,
            "similarity": 1 - distance_value
        })

    return retrieved_chunks
