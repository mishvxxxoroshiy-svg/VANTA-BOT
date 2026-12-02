"""Construct model providers from application settings."""

from vanta.config import Settings
from vanta.models.base import LLMProvider
from vanta.models.gemini import GeminiProvider


def create_model_provider(settings: Settings) -> LLMProvider:
    """Build the configured provider without leaking SDK types to callers."""
    if settings.llm_provider == "gemini":
        if settings.gemini_api_key is None:
            raise ValueError("GEMINI_API_KEY is required when LLM_PROVIDER=gemini.")
        return GeminiProvider(
            api_key=settings.gemini_api_key.get_secret_value(),
            model=settings.gemini_model,
            embedding_model=settings.gemini_embedding_model,
        )

    # Settings validation should make this unreachable; retain a safe guard.
    raise ValueError(f"Unsupported model provider: {settings.llm_provider}")
