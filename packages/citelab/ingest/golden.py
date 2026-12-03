"""Golden set validation for CiteLab."""

import json
import logging
from pathlib import Path
from typing import Any

from rapidfuzz import fuzz

logger = logging.getLogger(__name__)



def load_sections(sections_path: Path = Path("artifacts/sections.json")) -> dict[str, Any]:
    """Load sections from artifact."""
    if not sections_path.exists():
        raise FileNotFoundError(f"Sections not found at {sections_path}. Run ingestion first.")
    data: dict[str, Any] = json.loads(sections_path.read_text())
    return data


def verify_citation_span(
    quote: str,
    sections: dict[str, Any],
    threshold: float = 0.95,
) -> tuple[bool, str | None]:
    """Verify a citation quote exists verbatim in the source text."""

    quote_clean = quote.strip().lower()
    if not quote_clean:
        return False, "Empty quote"

    # Search all sections for the quote
    best_match = ""
    best_score = 0.0

    for section_path, section in sections.items():
        content = section.get("content", "").lower()
        if quote_clean in content:
            return True, section_path

        # Fuzzy match for near-exact matches
        score = fuzz.partial_ratio(quote_clean, content)
        if score > best_score:
            best_score = score
            best_match = section_path

    if best_score >= threshold * 100:
        return True, best_match

    return False, None


def span_check(
    golden_path: Path = Path("evals/golden/golden_v1.jsonl"),
    sections_path: Path = Path("artifacts/sections.json"),
    threshold: float = 0.95,
) -> dict[str, Any]:
    """Run span check on all citations in golden set."""
    questions: list[dict[str, Any]] = []
    with golden_path.open() as f:
        for line in f:
            questions.append(json.loads(line))

    sections = load_sections(sections_path)

    results: dict[str, Any] = {
        "total_questions": len(questions),
        "total_citations": 0,
        "verified": 0,
        "failed": 0,
        "failures": [],
    }

    for q in questions:
        for citation in q.get("citations", []):
            results["total_citations"] += 1
            quote = citation.get("quote", "")
            article_id = citation.get("article_id", "Unknown")

            verified, match = verify_citation_span(quote, sections, threshold)
            if verified:
                results["verified"] += 1
            else:
                results["failed"] += 1
                results["failures"].append({
                    "question_id": q.get("id"),
                    "article_id": article_id,
                    "quote": quote,
                    "reason": f"No match found (best: {match})" if match else "No match found",
                })

    logger.info(f"Span check: {results['verified']}/{results['total_citations']} citations verified")
    return results




if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO, stream=sys.stdout)

    # Run span check
    results = span_check()
    if results["failures"]:
        for _f in results["failures"][:5]:
            pass