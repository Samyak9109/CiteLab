"""FastAPI application entrypoint for CiteLab."""

from contextlib import asynccontextmanager
from typing import Any

from citelab.config import get_settings
from citelab.generate import get_answer_generator
from citelab.models import Answer
from citelab.router import get_router
from citelab.strategies.agentic import AgenticRetriever
from citelab.strategies.dense import DenseRetriever
from citelab.strategies.hybrid import HybridRetriever
from citelab.strategies.vectorless import VectorlessRetriever
from citelab.verify import get_verifier
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel


# Request/Response models
class AskRequest(BaseModel):
    question: str
    strategy: str | None = "auto"  # auto, dense, hybrid, vectorless, agentic
    k: int = 5

class AskResponse(BaseModel):
    answer: Answer
    strategy_used: str
    question_type: str | None = None

class CompareRequest(BaseModel):
    question: str
    k: int = 5

class CompareResponse(BaseModel):
    question: str
    results: dict[str, Answer]
    winner: str | None = None

class SectionRequest(BaseModel):
    section_id: str

# Strategy instances (lazy loaded)
_strategies: dict[str, Any] = {}


def _get_strategy(name: str):
    """Get or create strategy instance."""
    if name not in _strategies:
        if name == "dense":
            _strategies[name] = DenseRetriever()
        elif name == "hybrid":
            _strategies[name] = HybridRetriever()
        elif name == "vectorless":
            _strategies[name] = VectorlessRetriever()
        elif name == "agentic":
            _strategies[name] = AgenticRetriever()
        else:
            raise ValueError(f"Unknown strategy: {name}")
    return _strategies[name]


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Application lifespan manager."""
    # Startup
    yield
    # Shutdown


def create_app() -> FastAPI:
    """Create and configure FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title="CiteLab API",
        description="Eval-driven EU AI Act compliance assistant",
        version="0.1.0",
        lifespan=lifespan,
    )

    # CORS - restrict origins in production, allow all in dev
    if settings.environment == "production":
        allowed_origins = ["https://app.citelab.com", "https://citelab.com"]
    else:
        allowed_origins = ["*"]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=settings.environment == "production",
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    async def health_check():
        """Health check endpoint."""
        return {"status": "ok", "service": "citelab-api"}

    @app.get("/")
    async def root():
        """Root endpoint."""
        return {
            "name": "CiteLab API",
            "version": "0.1.0",
            "description": "Eval-driven EU AI Act compliance assistant",
        }

    @app.post("/api/ask", response_model=AskResponse)
    async def ask(request: AskRequest) -> AskResponse:
        """Ask a compliance question."""
        router = get_router()
        generator = get_answer_generator()
        verifier = get_verifier()

        # Route to optimal strategy
        strategy_name = router.route(request.question, request.strategy)
        question_type = router.classify_question(request.question).value

        # Retrieve passages
        strategy = _get_strategy(strategy_name)
        passages = strategy.retrieve(request.question, request.k)

        # Generate answer
        answer = generator.generate(request.question, passages, strategy_name)

        # Verify citations
        if answer.citations:
            verification_results = verifier.verify_answer(
                answer.text, answer.citations, passages
            )
            # Attach verification to claims
            for claim in answer.claims:
                for vr in verification_results:
                    if vr.citation.article_id in [c.article_id for c in claim.citations]:
                        claim.verification = vr
                        break

            # Build verification summary
            from citelab.models import VerificationStatus
            summary = dict.fromkeys(VerificationStatus, 0)
            for vr in verification_results:
                summary[vr.status] = summary.get(vr.status, 0) + 1
            answer.verification_summary = summary

        return AskResponse(
            answer=answer,
            strategy_used=strategy_name,
            question_type=question_type,
        )

    @app.post("/api/compare", response_model=CompareResponse)
    async def compare(request: CompareRequest) -> CompareResponse:
        """Compare all strategies on a question."""
        generator = get_answer_generator()
        verifier = get_verifier()
        strategies = ["dense", "hybrid", "vectorless", "agentic"]

        results = {}
        for name in strategies:
            strategy = _get_strategy(name)
            passages = strategy.retrieve(request.question, request.k)
            answer = generator.generate(request.question, passages, name)

            if answer.citations:
                verification_results = verifier.verify_answer(
                    answer.text, answer.citations, passages
                )
                for claim in answer.claims:
                    for vr in verification_results:
                        if vr.citation.article_id in [c.article_id for c in claim.citations]:
                            claim.verification = vr
                            break

            results[name] = answer

        # Determine winner (highest green rate)
        from citelab.models import VerificationStatus
        winner = None
        best_green = -1.0
        for name, ans in results.items():
            total = sum(ans.verification_summary.values())
            green = ans.verification_summary.get(VerificationStatus.SUPPORTED, 0)
            if total > 0:
                rate = green / total
                if rate > best_green:
                    best_green = rate
                    winner = name

        return CompareResponse(
            question=request.question,
            results=results,
            winner=winner,
        )

    @app.get("/api/section/{section_id}")
    async def get_section(section_id: str):
        """Get a specific section by ID."""
        import json
        from pathlib import Path

        sections_path = Path("artifacts/sections.json")
        if not sections_path.exists():
            raise HTTPException(status_code=404, detail="Sections not found")

        sections = json.loads(sections_path.read_text())
        if section_id not in sections:
            raise HTTPException(status_code=404, detail=f"Section {section_id} not found")

        return sections[section_id]

    return app


app = create_app()