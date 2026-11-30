"""Query router for CiteLab - routes questions to optimal retrieval strategy."""

import json
import logging
from pathlib import Path
from typing import Any

from citelab.llm import get_llm
from citelab.models import QuestionType

logger = logging.getLogger(__name__)

# Router prompt for question type classification
ROUTER_PROMPT = """Classify this EU AI Act compliance question into ONE of these types:

1. **definition** - "What is X?" (e.g., "What is a high-risk AI system?")
2. **obligation** - "What must X do?" (e.g., "What are provider obligations for high-risk AI?")
3. **procedure** - "How to do X?" (e.g., "How to conduct a conformity assessment?")
4. **cross_reference** - Cross-references (e.g., "Which articles does Article 6 refer to?")
5. **classification** - Classification questions (e.g., "Is real-time biometric ID high-risk?")
6. **exception** - Exceptions/exemptions (e.g., "What are the exceptions to Article 5?")

Question: {question}

Return ONLY the type name (e.g., "definition")."""


class QueryRouter:
    """Routes questions to optimal retrieval strategy via verdict table."""

    def __init__(self):
        self.llm = get_llm()
        self._verdict: dict[str, Any] | None = None
        self._verdict_path = Path("artifacts/verdict.json")

    def load_verdict(self) -> dict[str, Any]:
        """Load verdict table from artifact."""
        if self._verdict is not None:
            return self._verdict

        if self._verdict_path.exists():
            self._verdict = json.loads(self._verdict_path.read_text())
            return self._verdict

        # Default fallback if no verdict table
        self._verdict = {
            "winner_by_type": {
                "definition": "dense",
                "obligation": "hybrid",
                "procedure": "hybrid",
                "cross_reference": "vectorless",
                "classification": "hybrid",
                "exception": "agentic",
            }
        }
        return self._verdict

    def classify_question(self, question: str) -> QuestionType:
        """Classify question type using LLM."""
        prompt = ROUTER_PROMPT.format(question=question)
        response = self.llm.complete(prompt, temperature=0.0, max_tokens=20)
        type_str = response.strip().lower()

        try:
            return QuestionType(type_str)
        except ValueError:
            logger.warning(f"Unknown question type: {type_str}, defaulting to definition")
            return QuestionType.DEFINITION

    def get_optimal_strategy(self, question_type: QuestionType) -> str:
        """Look up optimal strategy from verdict table."""
        verdict = self.load_verdict()
        winner_by_type = verdict.get("winner_by_type", {})
        return winner_by_type.get(question_type.value, "hybrid")

    def route(self, question: str, strategy: str | None = None) -> str:
        """Determine final strategy to use."""
        if strategy and strategy != "auto":
            return strategy

        question_type = self.classify_question(question)
        optimal = self.get_optimal_strategy(question_type)
        logger.info(f"Question type: {question_type.value}, routed to: {optimal}")
        return optimal


def get_router() -> QueryRouter:
    """Get router instance."""
    return QueryRouter()