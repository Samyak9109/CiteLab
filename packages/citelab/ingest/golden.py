"""Golden set generation and validation for CiteLab."""

import json
import logging
import random
from pathlib import Path
from typing import Any

from rapidfuzz import fuzz

logger = logging.getLogger(__name__)

# Question types for the golden set
QUESTION_TYPES = [
    "definition",        # What is X? (e.g., "What is a high-risk AI system?")
    "obligation",        # What must X do? (e.g., "What are the obligations of providers of high-risk AI systems?")
    "procedure",         # How to do X? (e.g., "How to conduct a conformity assessment?")
    "cross_reference",   # References between articles (e.g., "Which articles does Article 6 refer to?")
    "classification",    # Classification questions (e.g., "Is biometric identification high-risk?")
    "exception",         # Exceptions/exemptions (e.g., "What are the exceptions to Article 5?")
]

GOLDEN_SET_PROMPT = """You are a legal expert creating a benchmark dataset for EU AI Act compliance.

Generate {count} diverse questions about the EU AI Act, distributed across these 6 types:
1. **definition** - "What is X?" (e.g., "What is a high-risk AI system?")
2. **obligation** - "What must X do?" (e.g., "What are provider obligations for high-risk AI?")
3. **procedure** - "How to do X?" (e.g., "How to conduct a conformity assessment?")
4. **cross_reference** - Cross-references between articles (e.g., "Which articles does Article 6 refer to?")
5. **classification** - Classification questions (e.g., "Is real-time biometric ID high-risk?")
6. **exception** - Exceptions/exemptions (e.g., "What are the exceptions to Article 5?")

Requirements:
- Questions must be specific and answerable from the Act text
- Include the exact article/paragraph citation for the answer
- Cover all chapters and annexes
- Mix of easy (direct lookup) and hard (multi-hop reasoning) questions
- No questions requiring external knowledge

Output format: JSONL with one question per line:
{{
  "id": "Q001",
  "question": "What is a high-risk AI system under the EU AI Act?",
  "type": "definition",
  "answer": "A high-risk AI system is defined in Article 6...",
  "citations": [
    {{"article_id": "Art. 6(1)", "quote": "high-risk AI systems...", "section_path": "..."}},
    {{"article_id": "Annex III 1(a)", "quote": "Biometric identification...", "section_path": "..."}}
  ],
  "difficulty": "easy|medium|hard",
  "holdout": false
}}

Generate {count} questions now."""


def generate_golden_set(
    _output_path: Path = Path("evals/golden/golden_v1.jsonl"),
    _count: int = 110,
) -> list[dict[str, Any]]:
    """Generate golden set using LLM (placeholder - to be implemented with actual LLM)."""
    # This is a placeholder - actual LLM generation would go here
    # For now, return empty list
    logger.warning("generate_golden_set not yet implemented - requires LLM gateway")
    res: list[dict[str, Any]] = []
    return res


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


def filter_holdout(
    golden_path: Path = Path("evals/golden/golden_v1.jsonl"),
    holdout_count: int = 20,
    output_path: Path = Path("evals/golden/golden_v1.jsonl"),
) -> list[dict[str, Any]]:
    """Mark holdout questions and save final golden set."""
    questions: list[dict[str, Any]] = []
    with golden_path.open() as f:
        for line in f:
            questions.append(json.loads(line))

    # Sort by difficulty and type for balanced holdout
    random.seed(42)
    random.shuffle(questions)

    # Mark last N as holdout, ensuring diversity across types
    type_counts: dict[str, int] = {}
    holdout: list[dict[str, Any]] = []
    main: list[dict[str, Any]] = []

    for q in questions:
        q_type = q.get("type", "unknown")
        if len(holdout) < holdout_count and type_counts.get(q_type, 0) < holdout_count // 6 + 1:
            q["holdout"] = True
            holdout.append(q)
            type_counts[q_type] = type_counts.get(q_type, 0) + 1
        else:
            q["holdout"] = False
            main.append(q)

    # If not enough holdout, add more
    while len(holdout) < holdout_count and main:
        q = main.pop()
        q["holdout"] = True
        holdout.append(q)

    final = main + holdout

    with output_path.open("w") as f:
        for q in final:
            f.write(json.dumps(q, ensure_ascii=False) + "\n")

    logger.info(f"Final golden set: {len(main)} main + {len(holdout)} holdout = {len(final)} total")
    return final


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO, stream=sys.stdout)

    # Run span check
    results = span_check()
    if results["failures"]:
        for _f in results["failures"][:5]:
            pass