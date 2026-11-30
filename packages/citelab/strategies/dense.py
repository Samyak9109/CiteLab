"""Dense retrieval strategy for CiteLab."""

import logging
from typing import Any

from citelab.embed import get_embedder
from citelab.models import Passage
from citelab.store.qdrant import get_qdrant_store
from citelab.strategies.base import BaseRetriever

logger = logging.getLogger(__name__)


class DenseRetriever(BaseRetriever):
    """Dense vector retrieval using cosine similarity."""

    def __init__(
        self,
        k: int = 5,
        score_threshold: float | None = None,
    ):
        super().__init__(k=k, score_threshold=score_threshold)
        self.embedder = get_embedder()
        self.qdrant = get_qdrant_store()

    @property
    def name(self) -> str:
        return "dense"

    def retrieve(self, question: str, k: int) -> list[Passage]:
        """Retrieve using dense vector cosine similarity."""
        # Generate query embedding
        query_vector = self.embedder.embed_query_dense(question)

        # Search Qdrant
        results = self.qdrant.search_dense(
            vector=query_vector,
            limit=k,
            score_threshold=self.score_threshold,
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

        logger.debug(f"Dense retrieved {len(passages)} passages for query")
        return passages