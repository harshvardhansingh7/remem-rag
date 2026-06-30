"""
FAISS-backed vector store.

Completely embedding-agnostic: it receives pre-computed embeddings as input
and never calls an embedding model itself. The caller (backend_remem.py)
supplies the embedding function, keeping this class decoupled from any
specific embedding provider.
"""

import os
import numpy as np
import faiss

from rag.document_loader import Document

_INDEX_FILE = "index.faiss"
_DOCS_FILE = "docs.npy"


class FAISSStore:

    def __init__(self, index: faiss.swigfaiss.IndexFlatIP, doc_texts: list):
        self._index = index
        self._doc_texts = doc_texts

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def search(self, embedding: list, k: int = 5) -> list:
        """Return up to k Documents closest to the given embedding (cosine sim)."""
        vec = np.array([embedding], dtype="float32")
        faiss.normalize_L2(vec)
        _, indices = self._index.search(vec, min(k, self._index.ntotal))
        return [Document(self._doc_texts[i]) for i in indices[0] if i >= 0]

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def save(self, dir_path: str) -> None:
        """Persist index and document texts to dir_path."""
        os.makedirs(dir_path, exist_ok=True)
        faiss.write_index(self._index, os.path.join(dir_path, _INDEX_FILE))
        np.save(os.path.join(dir_path, _DOCS_FILE),
                np.array(self._doc_texts, dtype=object))

    @classmethod
    def load(cls, dir_path: str) -> "FAISSStore":
        """Load a previously saved store from dir_path."""
        index = faiss.read_index(os.path.join(dir_path, _INDEX_FILE))
        doc_texts = np.load(
            os.path.join(dir_path, _DOCS_FILE), allow_pickle=True
        ).tolist()
        return cls(index, doc_texts)

    # ------------------------------------------------------------------
    # Factory
    # ------------------------------------------------------------------

    @classmethod
    def build(cls, documents, embed_batch_fn, dir_path: str = None) -> "FAISSStore":
        """Build a FAISS index from documents using embed_batch_fn.

        Args:
            documents:      list of Document objects (each has .page_content)
            embed_batch_fn: callable(list[str]) -> np.ndarray of shape (n, dim)
            dir_path:       if provided, saves the index for future restarts

        Returns:
            A ready-to-use FAISSStore.
        """
        texts = [doc.page_content for doc in documents]
        vectors = embed_batch_fn(texts).astype("float32")
        faiss.normalize_L2(vectors)

        dim = vectors.shape[1]
        index = faiss.IndexFlatIP(dim)   # cosine similarity after L2 norm
        index.add(vectors)

        store = cls(index, texts)
        if dir_path:
            store.save(dir_path)
            print(f"FAISS index ({index.ntotal} vectors, dim={dim}) saved to '{dir_path}'")
        return store
