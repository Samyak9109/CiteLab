"""Pydantic models for CiteLab."""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class QuestionType(StrEnum):
    """Types of questions in the golden set."""

    DEFINITION = "definition"
    OBLIGATION = "obligation"
    PROCEDURE = "procedure"
    CROSS_REFERENCE = "cross_reference"
    CLASSIFICATION = "classification"
    EXCEPTION = "exception"


class Difficulty(StrEnum):
    """Question difficulty levels."""

    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class VerificationStatus(StrEnum):
    """Citation verification status."""

    SUPPORTED = "supported"
    PARTIAL = "partial"
    UNSUPPORTED = "unsupported"
    NOT_FOUND = "not_found"


class Passage(BaseModel):
    """Retrieved passage with metadata."""

    text: str
    article_id: str
    paragraph: str
    page: int
    char_start: int
    char_end: int
    score: float
    strategy: str
    section_path: str | None = None


class Citation(BaseModel):
    """Citation with verification info."""

    article_id: str
    quote: str
    section_path: str | None = None
    char_start: int | None = None
    char_end: int | None = None


class VerificationResult(BaseModel):
    """Result of citation verification."""

    citation: Citation
    status: VerificationStatus
    matched_quote: str | None = None
    match_score: float = 0.0
    reason: str = ""


class Claim(BaseModel):
    """A claim in the generated answer."""

    text: str
    citations: list[Citation] = Field(default_factory=list)
    verification: VerificationResult | None = None


class Answer(BaseModel):
    """Complete answer with claims and verification."""

    text: str
    claims: list[Claim] = Field(default_factory=list)
    strategy: str
    citations: list[Citation] = Field(default_factory=list)
    verification_summary: dict[VerificationStatus, int] = Field(default_factory=dict)
    cost_usd: float = 0.0
    latency_ms: int = 0
    cached: bool = False


class Question(BaseModel):
    """Golden set question."""

    id: str
    question: str
    type: QuestionType
    answer: str
    citations: list[Citation] = Field(default_factory=list)
    difficulty: Difficulty = Difficulty.MEDIUM
    holdout: bool = False


class EvaluationResult(BaseModel):
    """Result of evaluating a strategy on a question."""

    question_id: str
    strategy: str
    answer: Answer
    metrics: dict[str, float] = Field(default_factory=dict)


class StrategyMetrics(BaseModel):
    """Aggregate metrics for a retrieval strategy."""

    strategy: str
    hit_at_1: float = 0.0
    hit_at_3: float = 0.0
    hit_at_5: float = 0.0
    mrr: float = 0.0
    abstention_rate: float = 0.0
    avg_latency_ms: float = 0.0
    avg_cost_usd: float = 0.0
    verification_green_rate: float = 0.0
    verification_red_rate: float = 0.0


class Verdict(BaseModel):
    """Final verdict comparing strategies."""

    question_type: QuestionType
    winner: str
    runner_up: str | None = None
    metrics: dict[str, StrategyMetrics] = Field(default_factory=dict)
    notes: str = ""


class RetrieverConfig(BaseModel):
    """Configuration for a retriever strategy."""

    name: str
    k: int = 5
    score_threshold: float | None = None
    rerank: bool = False
    params: dict[str, Any] = Field(default_factory=dict)