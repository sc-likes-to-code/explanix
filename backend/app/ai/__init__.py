"""AI integration layer (provider-agnostic)."""

from app.ai.provider import AINotConfiguredError, AIProviderError, GeminiProvider, LLMProvider, MockProvider
from app.ai.reasoning_service import ReasoningService
from app.core.config import AIProvider, Settings


def build_provider(settings: Settings) -> LLMProvider:
    if settings.ai_provider == AIProvider.GEMINI and settings.gemini_api_key:
        return GeminiProvider(
            settings.gemini_api_key,
            settings.gemini_model,
            settings.gemini_timeout_seconds,
            max_retries=settings.gemini_max_retries,
        )
    return MockProvider()


__all__ = [
    "AINotConfiguredError",
    "AIProviderError",
    "GeminiProvider",
    "LLMProvider",
    "MockProvider",
    "ReasoningService",
    "build_provider",
]
