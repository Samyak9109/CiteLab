"""Shared answer generation for CiteLab."""

import logging
import re
import time

from citelab.llm import get_llm
from citelab.models import Answer, Citation, Claim, Passage

logger = logging.getLogger(__name__)

# Shared system prompt for answer generation
ANSWER_SYSTEM_PROMPT = """You are a precise EU AI Act compliance assistant. Answer questions using ONLY the provided passages.

Rules:
1. Every claim MUST include a citation in [Art. N(p)] or [Annex X n(a)] format
2. Quote the exact text span supporting each claim
3. If passages don't contain the answer, say "Information not found in the provided text"
4. Be concise and factual - no speculation
5. Include "This is not legal advice" at the end

Format each claim as:
CLAIM: [your statement]
CITATION: [Art. N(p)] "exact quote from passage"
---

Example:
CLAIM: High-risk AI systems require conformity assessment before market placement.
CITATION: [Art. 16(1)] "Providers of high-risk AI systems shall ensure that their systems undergo the relevant conformity assessment procedure..."
---

Passages:
{passages}

Question: {question}

Answer:"""


class AnswerGenerator:
    """Generates answers with citations from retrieved passages."""

    def __init__(self) -> None:
        self.llm = get_llm()

    def format_passages(self, passages: list[Passage]) -> str:
        """Format passages for the prompt."""
        formatted = []
        for i, p in enumerate(passages, 1):
            article = p.article_id
            text = p.text[:500]  # Truncate long passages
            formatted.append(f"[{i}] {article}: {text}")
        return "\n\n".join(formatted)

    def generate(self, question: str, passages: list[Passage], strategy: str) -> Answer:
        """Generate answer from passages."""
        if not passages:
            return Answer(
                text="Information not found in the provided text. This is not legal advice.",
                strategy=strategy,
                citations=[],
                cost_usd=0.0,
                latency_ms=0,
            )

        prompt = ANSWER_SYSTEM_PROMPT.format(
            passages=self.format_passages(passages),
            question=question,
        )

        start = time.time()

        response = self.llm.complete(prompt)

        latency_ms = int((time.time() - start) * 1000)

        # Parse response into claims and citations
        claims, citations = self._parse_response(response)

        # Estimate cost (rough approximation)
        cost_usd = self._estimate_cost(prompt, response)

        return Answer(
            text=response,
            claims=claims,
            strategy=strategy,
            citations=citations,
            cost_usd=cost_usd,
            latency_ms=latency_ms,
        )

    def _parse_response(self, response: str) -> tuple[list[Claim], list[Citation]]:
        """Parse LLM response into claims and citations."""
        claims: list[Claim] = []
        citations: list[Citation] = []
        seen_citations: set[str] = set()

        # Simple parsing - in production would use more robust parsing
        lines = response.split("\n")
        current_claim = ""

        for raw_line in lines:
            line = raw_line.strip()
            if line.startswith("CLAIM:"):
                if current_claim:
                    claims.append(Claim(text=current_claim, citations=[c for c in citations if c.article_id in current_claim]))
                current_claim = line[6:].strip()
            elif line.startswith("CITATION:"):
                citation_text = line[9:].strip()
                # Extract article_id and quote
                match = re.match(r"(\[.*?\])\s*\"(.+?)\"", citation_text)
                if match:
                    article_id = match.group(1).strip("[]")
                    quote = match.group(2)
                    citation = Citation(article_id=article_id, quote=quote)
                    if article_id not in seen_citations:
                        citations.append(citation)
                        seen_citations.add(article_id)
            elif line == "---" or (not line and current_claim):
                claims.append(Claim(text=current_claim, citations=[c for c in citations if c.article_id in current_claim]))
                current_claim = ""

        # Don't forget last claim
        if current_claim:
            claims.append(Claim(text=current_claim, citations=[c for c in citations if c.article_id in current_claim]))

        return claims, citations

    def _estimate_cost(self, prompt: str, response: str) -> float:
        """Estimate API cost based on token counts."""
        # Rough approximation: 1 token ≈ 4 chars
        input_tokens = len(prompt) / 4
        output_tokens = len(response) / 4

        # Using Gemini Flash pricing as baseline
        input_cost = (input_tokens / 1_000_000) * 0.075
        output_cost = (output_tokens / 1_000_000) * 0.30
        return input_cost + output_cost


def get_answer_generator() -> AnswerGenerator:
    """Get answer generator instance."""
    return AnswerGenerator()