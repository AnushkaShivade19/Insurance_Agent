import hashlib
import logging
import math

from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)


def available():
    """Groq and Anthropic have no embedding models, so this needs a Gemini key."""
    return "gemini" in settings.LLM_KEYS


def model_id():
    """Stored beside each vector: vectors from different models or sizes cannot be compared."""
    return f"{settings.EMBEDDING_MODEL}@{settings.EMBEDDING_DIMENSIONS}"


def _normalize(vector):
    length = math.sqrt(sum(v * v for v in vector)) or 1.0
    return [round(v / length, 6) for v in vector]


def _embed(texts):
    import litellm
    result = litellm.embedding(
        model=f"gemini/{settings.EMBEDDING_MODEL}", input=texts, dimensions=settings.EMBEDDING_DIMENSIONS,
        api_key=settings.LLM_KEYS["gemini"], timeout=settings.LLM_TIMEOUT,
    )
    found = [_normalize(row["embedding"]) for row in result.data]
    if len(found) != len(texts) or any(len(vector) != settings.EMBEDDING_DIMENSIONS for vector in found):
        raise ValueError("The embedding service did not return one vector of the right size per text.")
    return found


def embed_documents(pairs):
    """[(title, text)] -> vectors, in one call."""
    # gemini-embedding-2 takes the task as a text prefix instead of a task_type field.
    return _embed([f"title: {title or 'none'} | text: {text}" for title, text in pairs])


def embed_query(text):
    key = f"emb:{model_id()}:{hashlib.sha256(text.encode()).hexdigest()}"
    vector = cache.get(key)
    if vector is None:
        vector = _embed([f"task: search result | query: {text}"])[0]
        cache.set(key, vector, 3600)
    return vector
