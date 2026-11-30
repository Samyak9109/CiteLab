"""Retriever protocol for CiteLab strategies."""

from abc import ABC, abstractmethod
from typing import Protocol

from citelab.models import Passage


class Retriever(Protocol):
    """Protocol for all retrieval strategies."""

    @abstractmethod
    def retrieve(self, question: str, k: int) -> list[Passage]:
        """Retrieve top-k passages for a question."""
        ...

    @property
    @abstractmethod
    def name(self) -> str:
        """Strategy name identifier."""
        ...


class BaseRetriever(ABC):
    """Base class with common retrieval utilities."""

    def __init__(self, k: int = 5, score_threshold: float | None = None):
        self.k = k
        self.score_threshold = score_threshold

    @abstractmethod
    def retrieve(self, question: str, k: int) -> list[Passage]:
        """Retrieve top-k passages for a question."""
        ...

    @property
    @abstractmethod
    def name(self) -> str:
        """Strategy name identifier."""
        ...

    def _apply_threshold(self, passages: list[Passage]) -> list[Passage]:
        """Filter passages by score threshold if set."""
        if self.score_threshold is None:
            return passages
        return [p for p in passages if p.score >= self.score_threshold]

    def _limit_results(self, passages: list[Passage], k: int) -> list[Passage]:
        """Limit to top-k results."""
        return passages[:k]