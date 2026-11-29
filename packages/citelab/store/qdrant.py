"""Qdrant vector store client for CiteLab."""

import logging
from typing import Any

from qdrant_client import QdrantClient, models
from qdrant_client.http.models import Distance, SparseVectorParams, VectorParams
from qdrant_client.models import SparseVector

from citelab.config import get_settings

logger = logging.getLogger(__name__)


class QdrantStore:
    """Manages Qdrant Cloud connection and operations."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.client: QdrantClient | None = None

    def connect(self) -> QdrantClient:
        """Create and return Qdrant client."""
        if self.client is None:
            self.client = QdrantClient(
                url=self.settings.qdrant.url,
                api_key=self.settings.qdrant.api_key,
                timeout=60,
            )
            logger.info(f"Connected to Qdrant at {self.settings.qdrant.url}")
        return self.client

    def close(self) -> None:
        """Close Qdrant connection."""
        if self.client:
            self.client.close()
            self.client = None

    def ensure_collection(self) -> None:
        """Create collection with dense and sparse vectors if not exists."""
        client = self.connect()
        collection_name = self.settings.qdrant.collection_name

        if client.collection_exists(collection_name):
            logger.info(f"Collection {collection_name} already exists")
            return

        logger.info(f"Creating collection {collection_name}")

        client.create_collection(
            collection_name=collection_name,
            vectors_config={
                self.settings.qdrant.dense_vector_name: VectorParams(
                    size=self.settings.llm.embedding_dim,
                    distance=Distance.COSINE,
                )
            },
            sparse_vectors_config={
                self.settings.qdrant.sparse_vector_name: SparseVectorParams()
            },
        )
        logger.info(f"Collection {collection_name} created")

    def upsert_points(self, points: list[models.PointStruct]) -> None:
        """Upsert points to collection."""
        client = self.connect()
        client.upsert(
            collection_name=self.settings.qdrant.collection_name,
            points=points,
        )
        logger.info(f"Upserted {len(points)} points")

    def search_dense(
        self,
        vector: list[float],
        limit: int = 10,
        score_threshold: float | None = None,
    ) -> list[models.ScoredPoint]:
        """Search using dense vector."""
        client = self.connect()
        return client.query_points(
            collection_name=self.settings.qdrant.collection_name,
            query=vector,
            using=self.settings.qdrant.dense_vector_name,
            limit=limit,
            score_threshold=score_threshold,
        ).points

    def search_sparse(
        self,
        sparse_vector: dict[int, float],
        limit: int = 10,
        score_threshold: float | None = None,
    ) -> list[models.ScoredPoint]:
        """Search using sparse (BM25) vector."""
        client = self.connect()
        sparse_vec = SparseVector(indices=list(sparse_vector.keys()), values=list(sparse_vector.values()))
        return client.query_points(
            collection_name=self.settings.qdrant.collection_name,
            query=sparse_vec,
            using=self.settings.qdrant.sparse_vector_name,
            limit=limit,
            score_threshold=score_threshold,
        ).points

    def search_hybrid(
        self,
        dense_vector: list[float],
        sparse_vector: dict[int, float],
        limit: int = 10,
    ) -> list[models.ScoredPoint]:
        """Search using hybrid (dense + sparse) with RRF."""
        client = self.connect()
        sparse_vec = SparseVector(indices=list(sparse_vector.keys()), values=list(sparse_vector.values()))
        prefetch = [
            models.Prefetch(
                query=dense_vector,
                using=self.settings.qdrant.dense_vector_name,
                limit=limit * 2,
            ),
            models.Prefetch(
                query=sparse_vec,
                using=self.settings.qdrant.sparse_vector_name,
                limit=limit * 2,
            ),
        ]
        return client.query_points(
            collection_name=self.settings.qdrant.collection_name,
            prefetch=prefetch,
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=limit,
        ).points

    def get_collection_info(self) -> dict[str, Any]:
        """Get collection statistics."""
        client = self.connect()
        info = client.get_collection(self.settings.qdrant.collection_name)
        return {
            "name": info.config.params.vectors,
            "points_count": info.points_count,
            "vectors_count": info.indexed_vectors_count,
        }


def get_qdrant_store() -> QdrantStore:
    """Get Qdrant store instance."""
    return QdrantStore()