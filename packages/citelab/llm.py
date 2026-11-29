"""LLM gateway for CiteLab."""

import asyncio
import logging

import litellm

from citelab.config import get_settings

logger = logging.getLogger(__name__)


class LLMGateway:
    """In-process LiteLLM gateway with rate limits, semaphores, prompt-hash caching, BYOK support, and fallback chains."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._cache: dict[str, str] = {}
        self._semaphores: dict[str, asyncio.Semaphore] = {}

    def _get_semaphore(self, model: str) -> asyncio.Semaphore:
        """Get or create semaphore for model."""
        if model not in self._semaphores:
            limit = self.settings.llm.semaphores.get(model, 10)
            self._semaphores[model] = asyncio.Semaphore(limit)
        return self._semaphores[model]

    def complete(
        self,
        prompt: str,
        model: str | None = None,
        temperature: float = 0.1,
        max_tokens: int = 4096,
        use_cache: bool = True,
    ) -> str:
        """Complete a prompt using LiteLLM with fallback chain."""
        if model is None:
            model = self.settings.get_generation_model()

        # Check cache
        if use_cache:
            cache_key = f"{model}:{hash(prompt)}"
            if cache_key in self._cache:
                logger.debug(f"Cache hit for {model}")
                return self._cache[cache_key]

        models_to_try = [model] + [m for m in self.settings.llm.generation_models if m != model]

        last_error: Exception | None = None
        for m in models_to_try:
            try:
                response = litellm.completion(
                    model=m,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=temperature,
                    max_tokens=max_tokens,
                    timeout=self.settings.llm.timeout,
                )

                content = response.choices[0].message.content or ""

                # Cache result
                if use_cache:
                    cache_key = f"{m}:{hash(prompt)}"
                    self._cache[cache_key] = content

                logger.debug(f"LLM completion successful with {m}")
                return content

            except Exception as e:
                logger.warning(f"LLM {m} failed: {e}")
                last_error = e
                continue

        raise RuntimeError(f"All models failed. Last error: {last_error}")

    async def acomplete(
        self,
        prompt: str,
        model: str | None = None,
        temperature: float = 0.1,
        max_tokens: int = 4096,
        use_cache: bool = True,
    ) -> str:
        """Async complete a prompt using LiteLLM with fallback chain."""
        if model is None:
            model = self.settings.get_generation_model()

        # Check cache
        if use_cache:
            cache_key = f"{model}:{hash(prompt)}"
            if cache_key in self._cache:
                logger.debug(f"Cache hit for {model}")
                return self._cache[cache_key]

        models_to_try = [model] + [m for m in self.settings.llm.generation_models if m != model]

        last_error: Exception | None = None
        for m in models_to_try:
            try:
                semaphore = self._get_semaphore(m)
                async with semaphore:
                    response = await litellm.acompletion(
                        model=m,
                        messages=[{"role": "user", "content": prompt}],
                        temperature=temperature,
                        max_tokens=max_tokens,
                        timeout=self.settings.llm.timeout,
                    )

                content = response.choices[0].message.content or ""

                # Cache result
                if use_cache:
                    cache_key = f"{m}:{hash(prompt)}"
                    self._cache[cache_key] = content

                logger.debug(f"LLM completion successful with {m}")
                return content

            except Exception as e:
                logger.warning(f"LLM {m} failed: {e}")
                last_error = e
                continue

        raise RuntimeError(f"All models failed. Last error: {last_error}")


def get_llm() -> LLMGateway:
    """Get LLM gateway instance."""
    return LLMGateway()