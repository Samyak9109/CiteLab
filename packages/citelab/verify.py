"""Citation verification engine for CiteLab."""

import json
import logging
from pathlib import Path
from typing import Any

from rapidfuzz import fuzz

from citelab.llm import get_llm
from citelab.models import Citation, Passage, VerificationResult, VerificationStatus

logger = logging.getLogger(__name__)

# Threshold for fuzzy quote matching
QUOTE_MATCH_THRESHOLD = 0.9


class CitationVerifier:
    """Verifies citations through 3 checks: exists, quote match, entailment."""

    def __init__(self):
        self.llm = get_llm()
        self._sections: dict[str, Any] | None = None

    def _load_sections(self) -> dict[str, Any]:
        """Load sections from artifact."""
        if self._sections is not None:
            return self._sections

        local_path = Path("artifacts/sections.json")
        if local_path.exists():
            self._sections = json.loads(local_path.read_text())
            return self._sections

        raise RuntimeError("Sections not found. Run ingestion first.")

    def verify_citation(
        self,
        citation: Citation,
        passages: list[Passage] | None = None,
        answer_text: str | None = None,
    ) -> VerificationResult:
        """Verify a single citation through all three checks."""
        # Check 1: Exists check
        exists = self._check_exists(citation)
        if not exists:
            return VerificationResult(
                citation=citation,
                status=VerificationStatus.NOT_FOUND,
                reason="Cited article/paragraph does not exist in the corpus",
            )

        # Check 2: Quote match check
        quote_matched, match_score, matched_quote = self._check_quote(citation, passages)
        if not quote_matched:
            return VerificationResult(
                citation=citation,
                status=VerificationStatus.UNSUPPORTED,
                match_score=match_score,
                reason=f"Quote not found in source (best match: {match_score:.2f})",
            )

        # Check 3: Support check (entailment)
        supported = self._check_support(citation, answer_text)
        if supported:
            return VerificationResult(
                citation=citation,
                status=VerificationStatus.SUPPORTED,
                matched_quote=matched_quote,
                match_score=match_score,
                reason="Citation fully supported by source text",
            )
        else:
            return VerificationResult(
                citation=citation,
                status=VerificationStatus.PARTIAL,
                matched_quote=matched_quote,
                match_score=match_score,
                reason="Citation partially supported - claim goes beyond source",
            )

    def verify_answer(self, answer_text: str, citations: list[Citation], passages: list[Passage]) -> list[VerificationResult]:
        """Verify all citations in an answer."""
        results = []
        for citation in citations:
            result = self.verify_citation(citation, passages, answer_text)
            results.append(result)
        return results

    def _check_exists(self, citation: Citation) -> bool:
        """Check if cited article/paragraph exists in the corpus."""
        sections = self._load_sections()
        article_id = citation.article_id

        # Check exact match
        if article_id in sections:
            return True

        # Check prefix match (e.g., "Art. 6" matches "Art. 6(1)")
        return any(section_id.startswith(article_id.rstrip("()")) for section_id in sections)

    def _check_quote(
        self,
        citation: Citation,
        passages: list[Passage] | None = None,
    ) -> tuple[bool, float, str | None]:
        """Check if quote exists verbatim in source text (fuzzy match >= 0.9)."""
        quote = citation.quote.strip()
        if not quote:
            return False, 0.0, None

        sections = self._load_sections()

        # Search in cited section first
        if citation.article_id in sections:
            content = sections[citation.article_id].get("content", "")
            if quote in content:
                return True, 1.0, quote
            score = fuzz.ratio(quote, content) / 100.0
            if score >= QUOTE_MATCH_THRESHOLD:
                return True, score, quote

        # Search in passages if provided
        if passages:
            for passage in passages:
                if passage.text and quote in passage.text:
                    return True, 1.0, quote
                if passage.text:
                    score = fuzz.ratio(quote, passage.text) / 100.0
                    if score >= QUOTE_MATCH_THRESHOLD:
                        return True, score, quote

        # Search all sections as fallback
        best_score = 0.0
        for section in sections.values():
            content = section.get("content", "")
            if content:
                score = fuzz.partial_ratio(quote, content) / 100.0
                best_score = max(best_score, score)

        return best_score >= QUOTE_MATCH_THRESHOLD, best_score, quote if best_score >= QUOTE_MATCH_THRESHOLD else None

    def _check_support(self, citation: Citation, answer_text: str | None = None) -> bool:
        """Check if the cited source actually supports the claim (LLM entailment)."""
        if not answer_text:
            # Without answer context, assume support if quote matches
            return True

        # Find the claim this citation supports
        sections = self._load_sections()
        source_text = ""
        if citation.article_id in sections:
            source_text = sections[citation.article_id].get("content", "")[:2000]

        if not source_text:
            return False

        prompt = f"""Does the source text support the answer claim?

Answer claim: {answer_text}
Citation: {citation.article_id} - "{citation.quote}"
Source text: {source_text}

The answer claim must be directly supported by the source text. If the claim adds information not in the source, or misrepresents the source, answer NO. If the source fully supports the claim, answer YES.

Answer only YES or NO."""

        response = self.llm.complete(prompt, temperature=0.0, max_tokens=10)
        return response.strip().upper().startswith("YES")


def get_verifier() -> CitationVerifier:
    """Get verifier instance."""
    return CitationVerifier()