"""Neon Postgres client for CiteLab."""

import hashlib
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

import asyncpg
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from citelab.config import get_settings

logger = logging.getLogger(__name__)


class PostgresStore:
    """Manages Neon Postgres connection and operations."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.engine: AsyncEngine | None = None
        self.session_factory: async_sessionmaker[AsyncSession] | None = None
        self._init_engine()

    def _init_engine(self) -> None:
        """Initialize async SQLAlchemy engine."""
        if not self.settings.neon.database_url:
            logger.warning("Neon database URL not configured")
            return

        self.engine = create_async_engine(
            self.settings.neon.database_url,
            pool_size=self.settings.neon.pool_size,
            max_overflow=self.settings.neon.max_overflow,
            pool_pre_ping=True,
        )
        self.session_factory = async_sessionmaker(
            self.engine, class_=AsyncSession, expire_on_commit=False
        )
        logger.info("Postgres engine initialized")

    @asynccontextmanager
    async def session(self) -> AsyncGenerator[AsyncSession, None]:
        """Get database session."""
        if not self.session_factory:
            raise RuntimeError("Postgres not initialized. Check database URL.")

        async with self.session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    async def close(self) -> None:
        """Close database connections."""
        if self.engine:
            await self.engine.dispose()
            self.engine = None

    async def execute_raw(self, query: str, *args: Any) -> list[dict[str, Any]]:
        """Execute raw SQL query via asyncpg."""
        if not self.settings.neon.database_url:
            raise RuntimeError("Postgres not initialized. Check database URL.")

        conn = await asyncpg.connect(self.settings.neon.database_url)
        try:
            records = await conn.fetch(query, *args)
            return [dict(r) for r in records]
        finally:
            await conn.close()

    async def init_schema(self) -> None:
        """Initialize database schema."""
        await self.execute_raw("""
            CREATE TABLE IF NOT EXISTS answer_cache (
                id SERIAL PRIMARY KEY,
                question_hash VARCHAR(64) NOT NULL UNIQUE,
                question TEXT NOT NULL,
                strategy VARCHAR(50) NOT NULL,
                answer JSONB NOT NULL,
                verification JSONB,
                cost_usd DECIMAL(10, 6),
                latency_ms INTEGER,
                created_at TIMESTAMPTZ DEFAULT NOW(),
                expires_at TIMESTAMPTZ
            );
            CREATE INDEX IF NOT EXISTS idx_answer_cache_hash ON answer_cache(question_hash);
            CREATE INDEX IF NOT EXISTS idx_answer_cache_expires ON answer_cache(expires_at);
        """)

        await self.execute_raw("""
            CREATE TABLE IF NOT EXISTS eval_runs (
                id SERIAL PRIMARY KEY,
                git_sha VARCHAR(40),
                golden_version VARCHAR(50),
                model_ids JSONB,
                prompt_hash VARCHAR(64),
                results JSONB,
                started_at TIMESTAMPTZ DEFAULT NOW(),
                completed_at TIMESTAMPTZ
            );
        """)

        await self.execute_raw("""
            CREATE TABLE IF NOT EXISTS request_logs (
                id SERIAL PRIMARY KEY,
                question_hash VARCHAR(64),
                strategy VARCHAR(50),
                model VARCHAR(100),
                tokens_in INTEGER,
                tokens_out INTEGER,
                cost_usd DECIMAL(10, 6),
                latency_ms INTEGER,
                verification JSONB,
                ip_hash VARCHAR(64),
                created_at TIMESTAMPTZ DEFAULT NOW()
            );
        """)

        logger.info("Database schema initialized")

    async def cache_answer(  # noqa: PLR0913, PLR0917
        self,
        question: str,
        strategy: str,
        answer: dict[str, Any],
        verification: dict[str, Any] | None = None,
        cost_usd: float = 0.0,
        latency_ms: int = 0,
    ) -> None:
        """Cache an answer with verification results."""
        question_hash = hashlib.sha256(f"{question}:{strategy}".encode()).hexdigest()

        await self.execute_raw(
            """
            INSERT INTO answer_cache (question_hash, question, strategy, answer, verification, cost_usd, latency_ms, expires_at)
            VALUES ($1, $2, $3, $4, $5, $6, $7, NOW() + INTERVAL '1 hour')
            ON CONFLICT (question_hash) DO UPDATE SET
                answer = EXCLUDED.answer,
                verification = EXCLUDED.verification,
                cost_usd = EXCLUDED.cost_usd,
                latency_ms = EXCLUDED.latency_ms,
                expires_at = EXCLUDED.expires_at
            """,
            question_hash,
            question,
            strategy,
            answer,
            verification,
            cost_usd,
            latency_ms,
        )

    async def get_cached_answer(self, question: str, strategy: str) -> dict[str, Any] | None:
        """Get cached answer if exists and not expired."""
        question_hash = hashlib.sha256(f"{question}:{strategy}".encode()).hexdigest()

        rows = await self.execute_raw(
            """
            SELECT answer, verification, cost_usd, latency_ms
            FROM answer_cache
            WHERE question_hash = $1 AND expires_at > NOW()
            """,
            question_hash,
        )

        if rows:
            row = rows[0]
            return {
                "answer": row["answer"],
                "verification": row["verification"],
                "cost_usd": float(row["cost_usd"]),
                "latency_ms": row["latency_ms"],
                "cached": True,
            }
        return None

    async def log_request(  # noqa: PLR0913, PLR0917
        self,
        question: str,
        strategy: str,
        model: str,
        tokens_in: int,
        tokens_out: int,
        cost_usd: float,
        latency_ms: int,
        verification: dict[str, Any] | None = None,
        ip: str | None = None,
    ) -> None:
        """Log request for analytics."""
        question_hash = hashlib.sha256(question.encode()).hexdigest()[:16]
        ip_hash = hashlib.sha256(ip.encode()).hexdigest()[:16] if ip else None

        await self.execute_raw(
            """
            INSERT INTO request_logs (question_hash, strategy, model, tokens_in, tokens_out, cost_usd, latency_ms, verification, ip_hash)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
            """,
            question_hash,
            strategy,
            model,
            tokens_in,
            tokens_out,
            cost_usd,
            latency_ms,
            verification,
            ip_hash,
        )


def get_postgres_store() -> PostgresStore:
    """Get Postgres store instance."""
    return PostgresStore()