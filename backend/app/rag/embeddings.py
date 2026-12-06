
from sentence_transformers import SentenceTransformer

MODEL_NAME = "intfloat/multilingual-e5-small"

# Load model once
model = SentenceTransformer(MODEL_NAME)

def generate_document_embedding(text: str):
    text = "passage: " + text
    embedding = model.encode(
        text,
        normalize_embeddings=True
    )
    return embedding.tolist()

def generate_query_embedding(text: str):
    text = "query: " + text
    embedding = model.encode(
        text,
        normalize_embeddings=True
    )
    return embedding.tolist()