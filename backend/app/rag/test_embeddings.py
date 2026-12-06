
from embeddings import (
    generate_document_embedding,
    generate_query_embedding
)

# Test medicine information
document = "Paracetamol is used to relieve pain and fever."

# Test user question
query = "What is paracetamol used for?"

doc_vector = generate_document_embedding(document)
query_vector = generate_query_embedding(query)

print("Document vector size:", len(doc_vector))
print("Query vector size:", len(query_vector))

print("Embedding module working successfully!")