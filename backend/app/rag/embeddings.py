import math
import os
from pathlib import Path
from dotenv import load_dotenv
from google import genai
from google.genai import types

# Load environment variables from project root
PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / ".env")

MODEL_NAME = "models/gemini-embedding-001"
OUTPUT_DIM = 384

_client = None


def _get_client() -> genai.Client:
    global _client
    if _client is None:
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is missing in environment variables.")
        _client = genai.Client(api_key=api_key)
    return _client


def _normalize(values: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in values))
    if norm == 0:
        return values
    return [v / norm for v in values]


def _embed(text: str, task_type: str) -> list[float]:
    client = _get_client()
    clean_text = (text or "").strip() or " "
    response = client.models.embed_content(
        model=MODEL_NAME,
        contents=clean_text,
        config=types.EmbedContentConfig(
            task_type=task_type,
            output_dimensionality=OUTPUT_DIM,
        ),
    )
    values = list(response.embeddings[0].values)
    return _normalize(values)


def generate_document_embedding(text: str) -> list[float]:
    return _embed(text, "RETRIEVAL_DOCUMENT")


def generate_query_embedding(text: str) -> list[float]:
    return _embed(text, "RETRIEVAL_QUERY")