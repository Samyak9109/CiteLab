"""Configuration settings for CiteLab."""

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class LLMSettings(BaseSettings):
    """LLM model configuration loaded from models.yaml."""

    model_config = SettingsConfigDict(extra="ignore")

    # Embedding models
    embedding_model: str = "intfloat/e5-small-v2"
    embedding_dim: int = 384

    # Generation models (primary + fallbacks)
    generation_models: list[str] = Field(default_factory=lambda: [
        "gemini/gemini-2.5-flash",
        "groq/gpt-oss-120b",
        "groq/gpt-oss-20b",
    ])

    # Router classifier model
    router_model: str = "groq/gpt-oss-20b"

    # Verifier support check model
    verifier_model: str = "groq/gpt-oss-20b"

    # Reranker model
    reranker_model: str = "BAAI/bge-reranker-v2-m3"

    # LiteLLM settings
    timeout: int = 60
    max_retries: int = 3
    temperature: float = 0.1
    max_tokens: int = 4096
    cache: bool = True

    # Semaphore limits (concurrent requests per model)
    semaphores: dict[str, int] = Field(default_factory=lambda: {
        "gemini/gemini-2.5-flash": 10,
        "groq/gpt-oss-120b": 5,
        "groq/gpt-oss-20b": 10,
        "ollama/llama3.1:8b": 3,
    })

    # Model pricing (USD per 1M tokens) - for cost tracking
    pricing: dict[str, dict[str, float]] = Field(default_factory=dict)


class QdrantSettings(BaseSettings):
    """Qdrant Cloud configuration."""

    model_config = SettingsConfigDict(env_prefix="QDRANT_", extra="ignore")

    url: str = ""
    api_key: str = ""
    collection_name: str = "citelab_eu_ai_act"
    dense_vector_name: str = "dense"
    sparse_vector_name: str = "bm25"


class NeonSettings(BaseSettings):
    """Neon Postgres configuration."""

    model_config = SettingsConfigDict(env_prefix="NEON_", extra="ignore")

    database_url: str = ""
    pool_size: int = 5
    max_overflow: int = 10


class R2Settings(BaseSettings):
    """Cloudflare R2 configuration."""

    model_config = SettingsConfigDict(env_prefix="R2_", extra="ignore")

    account_id: str = ""
    access_key_id: str = ""
    secret_access_key: str = ""
    bucket_name: str = "citelab-artifacts"
    public_url: str = ""


class LangfuseSettings(BaseSettings):
    """Langfuse observability configuration."""

    model_config = SettingsConfigDict(env_prefix="LANGFUSE_", extra="ignore")

    public_key: str = ""
    secret_key: str = ""
    host: str = "https://cloud.langfuse.com"
    enabled: bool = False


class Settings(BaseSettings):
    """Main application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Environment
    environment: str = "development"
    log_level: str = "INFO"

    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    api_workers: int = 1

    # Rate limiting
    rate_limit_requests: int = 100
    rate_limit_window: int = 60  # seconds

    # Cache
    cache_ttl: int = 3600  # seconds

    # BYOK
    allow_byok: bool = True

    # Sub-settings
    llm: LLMSettings = Field(default_factory=LLMSettings)
    qdrant: QdrantSettings = Field(default_factory=QdrantSettings)
    neon: NeonSettings = Field(default_factory=NeonSettings)
    r2: R2Settings = Field(default_factory=R2Settings)
    langfuse: LangfuseSettings = Field(default_factory=LangfuseSettings)

    @classmethod
    def load_models(cls, path: Path | None = None) -> dict[str, Any]:
        """Load model configuration from models.yaml."""
        if path is None:
            path = Path(__file__).parent.parent.parent.parent / "models.yaml"
        if path.exists():
            with path.open() as f:
                return yaml.safe_load(f) or {}
        return {}

    def get_generation_model(self) -> str:
        """Get the first available generation model."""
        return self.llm.generation_models[0] if self.llm.generation_models else "gemini/gemini-2.5-flash"


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


def load_models_config(path: Path | None = None) -> dict[str, Any]:
    """Load models.yaml configuration."""
    return Settings.load_models(path)