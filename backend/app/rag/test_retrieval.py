
from backend.app.db.session import SessionLocal
from backend.app.rag.retrieval import retrieve_relevant_chunks

db = SessionLocal()

try:
    query = "What is Paracetamol used for?"

    results = retrieve_relevant_chunks(
        db=db,
        query=query,
        top_k=3
    )

    print("\nUser Question:", query)
    print("\nRetrieved Medical Information:\n")

    for i, result in enumerate(results, 1):
        print(f"\nResult {i}:")
        print("Content:", result["content"])
        print("Similarity:", result["similarity"])

finally:
    db.close()
