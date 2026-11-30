"""Evaluation metrics for CiteLab."""

import logging
from dataclasses import dataclass
from typing import Any

from citelab.models import Passage, Question

logger = logging.getLogger(__name__)


@dataclass
class RetrievalMetrics:
    """Metrics for a single question retrieval."""
    question_id: str
    strategy: str
    hit_at_1: bool = False
    hit_at_3: bool = False
    hit_at_5: bool = False
    mrr: float = 0.0
    retrieved_count: int = 0
    latency_ms: int = 0
    cost_usd: float = 0.0


def compute_retrieval_metrics(
    question: Question,
    retrieved: list[Passage],
    k_values: list[int] | None = None,
) -> RetrievalMetrics:
    """Compute retrieval metrics for a single question."""
    # Get gold article IDs from question citations
    if k_values is None:
        k_values = [1, 3, 5]
    gold_article_ids = set()
    for citation in question.citations:
        gold_article_ids.add(citation.article_id)

    # Check hits at each k
    hits = {}
    mrr = 0.0
    found = False

    for i, passage in enumerate(retrieved, 1):
        if passage.article_id in gold_article_ids:
            if not found:
                mrr = 1.0 / i
                found = True
            # Mark all k >= i as hit
            for k in k_values:
                if i <= k:
                    hits[k] = True

    # Default to False for non-hit k values
    for k in k_values:
        hits.setdefault(k, False)

    return RetrievalMetrics(
        question_id=question.id,
        strategy="",  # Filled by caller
        hit_at_1=hits.get(1, False),
        hit_at_3=hits.get(3, False),
        hit_at_5=hits.get(5, False),
        mrr=mrr,
        retrieved_count=len(retrieved),
    )


def aggregate_metrics(
    results: list[RetrievalMetrics],
) -> dict[str, float]:
    """Aggregate metrics across all questions."""
    if not results:
        return {}

    n = len(results)
    return {
        "hit_at_1": sum(r.hit_at_1 for r in results) / n,
        "hit_at_3": sum(r.hit_at_3 for r in results) / n,
        "hit_at_5": sum(r.hit_at_5 for r in results) / n,
        "mrr": sum(r.mrr for r in results) / n,
        "avg_retrieved": sum(r.retrieved_count for r in results) / n,
        "avg_latency_ms": sum(r.latency_ms for r in results) / n,
        "avg_cost_usd": sum(r.cost_usd for r in results) / n,
    }


def compute_verification_metrics(
    answers: list[Any],  # Answer objects
) -> dict[str, float]:
    """Compute citation verification metrics."""
    if not answers:
        return {}

    total_claims = 0
    supported = 0
    partial = 0
    unsupported = 0
    not_found = 0

    for answer in answers:
        for claim in getattr(answer, "claims", []):
            verification = getattr(claim, "verification", None)
            if verification:
                total_claims += 1
                status = getattr(verification, "status", None)
                if status == "supported":
                    supported += 1
                elif status == "partial":
                    partial += 1
                elif status == "unsupported":
                    unsupported += 1
                elif status == "not_found":
                    not_found += 1

    if total_claims == 0:
        return {}

    return {
        "green_rate": supported / total_claims,
        "amber_rate": partial / total_claims,
        "red_rate": unsupported / total_claims,
        "not_found_rate": not_found / total_claims,
        "total_claims": total_claims,
    }


def compute_faithfulness(
    _answer_text: str,
    _passages: list[Passage],
) -> float:
    """Compute faithfulness score (answer matches passages)."""
    # Placeholder - would use LLM judge or entailment check
    return 1.0


def compute_answer_correctness(
    _answer_text: str,
    _gold_answer: str,
) -> float:
    """Compute answer correctness against gold answer."""
    # Placeholder - would use LLM judge or semantic similarity
    return 1.0