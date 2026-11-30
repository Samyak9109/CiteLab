"""FastMCP server for CiteLab."""

from citelab.generate import get_answer_generator
from citelab.models import Answer
from citelab.router import get_router
from citelab.strategies.agentic import AgenticRetriever
from citelab.strategies.dense import DenseRetriever
from citelab.strategies.hybrid import HybridRetriever
from citelab.strategies.vectorless import VectorlessRetriever
from citelab.verify import get_verifier
from fastmcp import FastMCP

# Create MCP server
mcp = FastMCP("citelab")

# Strategy instances
_strategies = {
    "dense": DenseRetriever(),
    "hybrid": HybridRetriever(),
    "vectorless": VectorlessRetriever(),
    "agentic": AgenticRetriever(),
}

router = get_router()
generator = get_answer_generator()
verifier = get_verifier()


def _run_strategy(question: str, strategy_name: str, k: int = 5) -> Answer:
    """Run a single strategy and return verified answer."""
    strategy = _strategies[strategy_name]
    passages = strategy.retrieve(question, k)
    answer = generator.generate(question, passages, strategy_name)

    if answer.citations:
        verification_results = verifier.verify_answer(
            answer.text, answer.citations, passages
        )
        for claim in answer.claims:
            for vr in verification_results:
                if vr.citation.article_id in [c.article_id for c in claim.citations]:
                    claim.verification = vr
                    break

    return answer


@mcp.tool()
def ask(question: str, strategy: str = "auto", k: int = 5) -> dict:
    """Ask a compliance question about the EU AI Act.

    Args:
        question: The compliance question to answer
        strategy: Retrieval strategy (auto, dense, hybrid, vectorless, agentic)
        k: Number of passages to retrieve

    Returns:
        Verified answer with citations
    """
    if strategy == "auto":
        strategy = router.route(question)

    answer = _run_strategy(question, strategy, k)

    return {
        "text": answer.text,
        "strategy": strategy,
        "citations": [
            {"article_id": c.article_id, "quote": c.quote}
            for c in answer.citations
        ],
        "verification_summary": answer.verification_summary,
        "cost_usd": answer.cost_usd,
        "latency_ms": answer.latency_ms,
        "not_legal_advice": True,
    }


@mcp.tool()
def retrieve(question: str, strategy: str, k: int = 5) -> dict:
    """Retrieve relevant passages using a specific strategy.

    Args:
        question: The question to retrieve passages for
        strategy: Retrieval strategy (dense, hybrid, vectorless, agentic)
        k: Number of passages to retrieve

    Returns:
        Retrieved passages with metadata
    """
    strategy_obj = _strategies[strategy]
    passages = strategy_obj.retrieve(question, k)

    return {
        "strategy": strategy,
        "passages": [
            {
                "text": p.text,
                "article_id": p.article_id,
                "paragraph": p.paragraph,
                "page": p.page,
                "score": p.score,
            }
            for p in passages
        ],
    }


@mcp.tool()
def compare(question: str, k: int = 5) -> dict:
    """Compare all retrieval strategies on a question.

    Args:
        question: The question to compare strategies on
        k: Number of passages per strategy

    Returns:
        Comparison results with winner
    """
    from citelab.generate import get_answer_generator
    from citelab.verify import get_verifier

    generator = get_answer_generator()
    verifier = get_verifier()
    strategies = ["dense", "hybrid", "vectorless", "agentic"]

    results = {}
    for name in strategies:
        strategy = _strategies[name]
        passages = strategy.retrieve(question, k)
        answer = generator.generate(question, passages, name)

        if answer.citations:
            verification_results = verifier.verify_answer(
                answer.text, answer.citations, passages
            )
            for claim in answer.claims:
                for vr in verification_results:
                    if vr.citation.article_id in [c.article_id for c in claim.citations]:
                        claim.verification = vr
                        break

        results[name] = {
            "text": answer.text,
            "citations": [
                {"article_id": c.article_id, "quote": c.quote}
                for c in answer.citations
            ],
            "verification_summary": answer.verification_summary,
        }

    # Determine winner
    from citelab.models import VerificationStatus
    winner = None
    best_green = -1.0
    for name, ans in results.items():
        total = sum(ans["verification_summary"].values())
        green = ans["verification_summary"].get(VerificationStatus.SUPPORTED.value, 0)
        if total > 0:
            rate = green / total
            if rate > best_green:
                best_green = rate
                winner = name

    return {
        "question": question,
        "results": results,
        "winner": winner,
    }


@mcp.tool()
def get_section(section_id: str) -> dict:
    """Get a specific section of the EU AI Act by ID.

    Args:
        section_id: Article/section ID (e.g., "Art. 6", "Annex III")

    Returns:
        Section content with metadata
    """
    import json
    from pathlib import Path

    sections_path = Path("artifacts/sections.json")
    if not sections_path.exists():
        return {"error": "Sections not found"}

    sections = json.loads(sections_path.read_text())
    if section_id not in sections:
        return {"error": f"Section {section_id} not found"}

    return sections[section_id]


@mcp.tool()
def verify(question: str, answer_text: str, citations: list[dict]) -> dict:
    """Verify citations in an answer.

    Args:
        question: Original question
        answer_text: Answer text to verify
        citations: List of {"article_id": "...", "quote": "..."}

    Returns:
        Verification results for each citation
    """
    from citelab.models import Citation
    from citelab.verify import get_verifier

    verifier = get_verifier()
    citations_obj = [Citation(article_id=c["article_id"], quote=c["quote"]) for c in citations]

    # We need passages for quote checking - retrieve with hybrid
    passages = _strategies["hybrid"].retrieve(question, 10)

    results = verifier.verify_answer(answer_text, citations_obj, passages)

    return {
        "verifications": [
            {
                "citation": {"article_id": r.citation.article_id, "quote": r.citation.quote},
                "status": r.status.value,
                "matched_quote": r.matched_quote,
                "match_score": r.match_score,
                "reason": r.reason,
            }
            for r in results
        ]
    }


# Resources
@mcp.resource("corpus://tree")
def corpus_tree() -> str:
    """Return the full section tree of the EU AI Act."""
    from pathlib import Path

    tree_path = Path("artifacts/tree.json")
    if not tree_path.exists():
        return "{}"
    return tree_path.read_text()


@mcp.resource("corpus://sections")
def corpus_sections() -> str:
    """Return all sections of the EU AI Act."""
    from pathlib import Path

    sections_path = Path("artifacts/sections.json")
    if not sections_path.exists():
        return "{}"
    return sections_path.read_text()


@mcp.resource("report://verdict")
def verdict_report() -> str:
    """Return the current verdict table."""
    from pathlib import Path

    verdict_path = Path("artifacts/verdict.json")
    if not verdict_path.exists():
        return "{}"
    return verdict_path.read_text()


if __name__ == "__main__":
    mcp.run()