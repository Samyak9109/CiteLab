"""Evaluation test suite for CiteLab."""

import pytest

from citelab.evals.metrics import RetrievalMetrics, aggregate_metrics, compute_retrieval_metrics
from citelab.generate import AnswerGenerator
from citelab.models import Citation, Difficulty, Passage, Question, QuestionType
from citelab.strategies.dense import DenseRetriever
from citelab.strategies.hybrid import HybridRetriever

# Sample test question
SAMPLE_QUESTION = Question(
    id="Q001",
    question="What is a high-risk AI system?",
    type=QuestionType.DEFINITION,
    answer="A high-risk AI system is defined in Article 6...",
    citations=[
        Citation(article_id="Art. 6(1)", quote="high-risk AI systems..."),
        Citation(article_id="Annex III 1(a)", quote="Biometric identification..."),
    ],
    difficulty=Difficulty.EASY,
    holdout=False,
)


class TestMetrics:
    """Test metric computation."""

    def test_compute_retrieval_metrics_hit(self):
        """Test hit@k computation."""
        passages = [
            Passage(
                text="High-risk AI systems...",
                article_id="Art. 6(1)",
                paragraph="1",
                page=10,
                char_start=0,
                char_end=100,
                score=0.9,
                strategy="dense",
            ),
            Passage(
                text="Other content...",
                article_id="Art. 5(1)",
                paragraph="1",
                page=5,
                char_start=0,
                char_end=100,
                score=0.8,
                strategy="dense",
            ),
        ]

        metrics = compute_retrieval_metrics(SAMPLE_QUESTION, passages)

        assert metrics.hit_at_1 is True  # First passage matches
        assert metrics.hit_at_3 is True
        assert metrics.hit_at_5 is True
        assert metrics.mrr == 1.0  # Found at rank 1

    def test_compute_retrieval_metrics_no_hit(self):
        """Test when no gold articles retrieved."""
        passages = [
            Passage(
                text="Unrelated content...",
                article_id="Art. 10(1)",
                paragraph="1",
                page=20,
                char_start=0,
                char_end=100,
                score=0.9,
                strategy="dense",
            ),
        ]

        metrics = compute_retrieval_metrics(SAMPLE_QUESTION, passages)

        assert metrics.hit_at_1 is False
        assert metrics.hit_at_3 is False
        assert metrics.hit_at_5 is False
        assert metrics.mrr == 0.0

    def test_compute_retrieval_metrics_hit_at_3(self):
        """Test hit at rank 3."""
        passages = [
            Passage(text="...", article_id="Art. 10(1)", paragraph="1", page=20, char_start=0, char_end=100, score=0.9, strategy="dense"),
            Passage(text="...", article_id="Art. 11(1)", paragraph="1", page=21, char_start=0, char_end=100, score=0.8, strategy="dense"),
            Passage(text="High-risk AI systems...", article_id="Art. 6(1)", paragraph="1", page=10, char_start=0, char_end=100, score=0.7, strategy="dense"),
        ]

        metrics = compute_retrieval_metrics(SAMPLE_QUESTION, passages)

        assert metrics.hit_at_1 is False
        assert metrics.hit_at_3 is True
        assert metrics.mrr == 1.0 / 3

    def test_aggregate_metrics(self):
        """Test metrics aggregation."""

        results = [
            RetrievalMetrics(question_id="Q001", strategy="dense", hit_at_1=True, hit_at_3=True, hit_at_5=True, mrr=1.0, retrieved_count=5),
            RetrievalMetrics(question_id="Q002", strategy="dense", hit_at_1=False, hit_at_3=True, hit_at_5=True, mrr=0.5, retrieved_count=5),
            RetrievalMetrics(question_id="Q003", strategy="dense", hit_at_1=False, hit_at_3=False, hit_at_5=False, mrr=0.0, retrieved_count=5),
        ]

        agg = aggregate_metrics(results)

        assert agg["hit_at_1"] == 1/3
        assert agg["hit_at_3"] == 2/3
        assert agg["hit_at_5"] == 2/3
        assert agg["mrr"] == (1.0 + 0.5 + 0.0) / 3


class TestRetrieverProtocol:
    """Test that retrievers implement the protocol."""

    def test_dense_retriever_exists(self):
        """DenseRetriever class exists and has required methods."""
        retriever = DenseRetriever()
        assert hasattr(retriever, "retrieve")
        assert hasattr(retriever, "name")
        assert retriever.name == "dense"

    def test_hybrid_retriever_exists(self):
        """HybridRetriever class exists and has required methods."""
        retriever = HybridRetriever()
        assert hasattr(retriever, "retrieve")
        assert hasattr(retriever, "name")
        assert retriever.name == "hybrid"


class TestAnswerGenerator:
    """Test answer generation."""

    def test_generator_exists(self):
        """AnswerGenerator class exists."""
        gen = AnswerGenerator()
        assert hasattr(gen, "generate")

    def test_format_passages(self):
        """Test passage formatting."""
        gen = AnswerGenerator()
        passages = [
            Passage(text="Test passage", article_id="Art. 6(1)", paragraph="1", page=10, char_start=0, char_end=100, score=0.9, strategy="dense"),
        ]
        formatted = gen.format_passages(passages)
        assert "[1] Art. 6(1): Test passage" in formatted


# Smoke tests (no LLM calls)
@pytest.mark.smoke
class TestSmoke:
    """Smoke tests that run without LLM calls."""

    def test_dense_retriever_init(self):
        """DenseRetriever initializes without errors."""
        DenseRetriever()

    def test_hybrid_retriever_init(self):
        """HybridRetriever initializes without errors."""
        HybridRetriever()

    def test_answer_generator_init(self):
        """AnswerGenerator initializes without errors."""
        AnswerGenerator()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])