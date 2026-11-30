"""FastAPI application entrypoint for CiteLab."""

from contextlib import asynccontextmanager

from citelab.config import get_settings
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware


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

    return app


app = create_app()