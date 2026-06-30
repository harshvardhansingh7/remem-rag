"""
Single embedding pipeline for the entire project.

To swap the provider (e.g., OpenAI, VoyageAI, sentence-transformers),
change only this file. The function signatures are the contract:

    embed(text: str) -> list[float]          — one text, for query-time use
    embed_batch(texts: list[str]) -> ndarray — many texts, for indexing

Everything else (FAISS store, remem integration, RAG pipeline) imports
from here and never knows which library is running underneath.
"""

import numpy as np
from fastembed import TextEmbedding

_MODEL_NAME = "BAAI/bge-small-en-v1.5"
_model: TextEmbedding | None = None


def _get_model() -> TextEmbedding:
    global _model
    if _model is None:
        print(f"Loading embedding model: {_MODEL_NAME}")
        _model = TextEmbedding(_MODEL_NAME)
    return _model


def embed(text: str) -> list:
    """Embed one text string. Returns a list of floats (384 dimensions)."""
    return next(_get_model().embed([text])).tolist()


def embed_batch(texts: list) -> np.ndarray:
    """Embed multiple texts. Returns float32 ndarray of shape (n, 384).

    Significantly faster than calling embed() in a loop.
    Used during document indexing at startup.
    """
    return np.array(list(_get_model().embed(texts)), dtype="float32")
