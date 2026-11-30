"""Hybrid retrieval strategy for CiteLab (dense + BM25 with RRF + rerank)."""

import logging
from typing import Any

from fastembed import TextEmbedding

from citelab.embed import get_embedder
from citelab.models import Passage
from citelab.store.qdrant import get_qdrant_store
from citelab.strategies.base import BaseRetriever

logger = logging.getLogger(__name__)


class HybridRetriever(BaseRetriever):
    """Hybrid retrieval: RRF fusion of dense + sparse, with cross-encoder rerank."""

    def __init__(
        self,
        k: int = 5,
        score_threshold: float | None = None,
        rerank: bool = True,
        rerank_model: str = "BAAI/bge-reranker-v2-m3",
        prefetch_limit: int = 20,
    ):
        super().__init__(k=k, score_threshold=score_threshold)
        self.embedder = get_embedder()
        self.qdrant = get_qdrant_store()
        self.rerank = rerank
        self.rerank_model_name = rerank_model
        self.prefetch_limit = prefetch_limit
        self._reranker: TextEmbedding | None = None

    @property
    def name(self) -> str:
        return "hybrid"

    @property
    def reranker(self) -> TextEmbedding:
        """Lazy load cross-encoder reranker."""
        if self._reranker is None:
            logger.info(f"Loading reranker model: {self.rerank_model_name}")
            self._reranker = TextEmbedding(
                model_name=self.rerank_model_name,
                cache_dir=".cache/fastembed",
            )
        return self._reranker

    def retrieve(self, question: str, k: int) -> list[Passage]:
        """Retrieve using hybrid (dense + sparse) with RRF and optional rerank."""
        # Generate query embeddings
        dense_vector = self.embedder.embed_query_dense(question)
        sparse_vector = self.embedder.embed_query_sparse(question)

        # Search with hybrid RRF
        results = self.qdrant.search_hybrid(
            dense_vector=dense_vector,
            sparse_vector=sparse_vector,
            limit=min(self.prefetch_limit, k * 4),  # Fetch more for reranking
        )

        # Convert to Passage objects
        passages = []
        for result in results:
            payload: dict[str, Any] = result.payload or {}
            passage = Passage(
                text=payload.get("text", ""),
                article_id=payload.get("article_id", "Unknown"),
                paragraph=payload.get("paragraph", ""),
                page=payload.get("page", 0),
                char_start=payload.get("char_start", 0),
                char_end=payload.get("char_end", 0),
                score=result.score,
                strategy=self.name,
                section_path=payload.get("section_path"),
            )
            passages.append(passage)

        # Apply cross-encoder reranking if enabled
        if self.rerank and passages:
            passages = self._rerank_passages(question, passages)

        # Limit to k
        passages = self._limit_results(passages, k)

        logger.debug(f"Hybrid retrieved {len(passages)} passages for query")
        return passages

    def _rerank_passages(self, question: str, passages: list[Passage]) -> list[Passage]:
        """Rerank passages using cross-encoder."""
        if not passages:
            return passages

        try:
            # Prepare pairs for reranking
            pairs = [(question, p.text) for p in passages]

            # Get reranker scores (cross-encoder)
            reranker = self.reranker
            scores = list(reranker.embed([f"{q} [SEP] {p}" for q, p in pairs]))

            # Update passage scores with reranker scores
            for passage, score in zip(passages, scores, strict=False):
                passage.score = float(score)

            # Sort by reranked score descending
            passages.sort(key=lambda p: p.score, reverse=True)

            logger.debug(f"Reranked {len(passages)} passages")
        except Exception as e:
            logger.warning(f"Reranking failed, keeping original order: {e}")

        return passages