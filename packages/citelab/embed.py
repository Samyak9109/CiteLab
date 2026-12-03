"""Embedding utilities for CiteLab."""

import logging

from fastembed import SparseTextEmbedding, TextEmbedding

from citelab.config import get_settings

logger = logging.getLogger(__name__)


class Embedder:
    """Handles dense and sparse embeddings."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._dense_model: TextEmbedding | None = None
        self._sparse_model: SparseTextEmbedding | None = None

    @property
    def dense_model(self) -> TextEmbedding:
        """Lazy load dense embedding model."""
        if self._dense_model is None:
            logger.info(f"Loading dense embedding model: {self.settings.llm.embedding_model}")
            self._dense_model = TextEmbedding(
                model_name=self.settings.llm.embedding_model,
                cache_dir=".cache/fastembed",
            )
        return self._dense_model

    @property
    def sparse_model(self) -> SparseTextEmbedding:
        """Lazy load sparse (BM25) embedding model."""
        if self._sparse_model is None:
            logger.info(f"Loading sparse embedding model: {self.settings.llm.embedding_model}")
            self._sparse_model = SparseTextEmbedding(
                model_name="Qdrant/bm25",
                cache_dir=".cache/fastembed",
            )
        return self._sparse_model

    def embed_dense(self, texts: list[str]) -> list[list[float]]:
        """Generate dense embeddings for texts."""
        embeddings = list(self.dense_model.embed(texts))
        return [e.tolist() for e in embeddings]

    def embed_sparse(self, texts: list[str]) -> list[dict[int, float]]:
        """Generate sparse (BM25) embeddings for texts."""
        sparse_embeddings = list(self.sparse_model.embed(texts))
        result = []
        for emb in sparse_embeddings:
            # Convert to dict format expected by Qdrant
            sparse_dict = {int(idx): float(val) for idx, val in zip(emb.indices, emb.values, strict=False)}
            result.append(sparse_dict)
        return result

    def embed_query_dense(self, text: str) -> list[float]:
        """Generate dense embedding for a single query."""
        emb = list(self.dense_model.embed([text]))[0]
        return list(emb)

    def embed_query_sparse(self, text: str) -> dict[int, float]:
        """Generate sparse embedding for a single query."""
        emb = list(self.sparse_model.embed([text]))[0]
        return {int(idx): float(val) for idx, val in zip(emb.indices, emb.values, strict=False)}


async def get_embedding_remote(text: str, model: str = "intfloat/e5-small-v2") -> list[float]:  # noqa: ARG001
    """Get embedding via remote API (fallback)."""
    # This would use LiteLLM or direct API call for embedding
    # For now, use local fastembed
    embedder = Embedder()
    return embedder.embed_query_dense(text)


_EMBEDDER: Embedder | None = None

def get_embedder() -> Embedder:
    """Get shared singleton embedder instance."""
    global _EMBEDDER
    if _EMBEDDER is None:
        _EMBEDDER = Embedder()
    return _EMBEDDER