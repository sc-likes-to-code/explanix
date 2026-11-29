"""LLM provider abstraction.

Engines never import a vendor SDK. They depend on ``LLMProvider``, which
returns validated Pydantic objects. ``GeminiProvider`` is the production
implementation; ``MockProvider`` is an explicit test double.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from app.ai.parser import parse_structured
from app.core.logging import get_logger

logger = get_logger(__name__)

T = TypeVar("T", bound=BaseModel)


class AIProviderError(RuntimeError):
    """The provider failed or returned output that did not match the schema."""


class AINotConfiguredError(AIProviderError):
    pass


class LLMProvider(Protocol):
    name: str
    model: str | None

    async def generate_structured(self, *, system: str, prompt: str, schema: type[T]) -> T: ...


class GeminiProvider:
    """Google Gemini via the official Google Gen AI SDK (``google-genai``)."""

    name = "gemini"

    def __init__(self, api_key: str, model: str, timeout_seconds: float = 20.0) -> None:
        from google import genai  # imported lazily so tests never need the SDK configured

        self._client = genai.Client(api_key=api_key)
        self.model = model
        self._timeout = timeout_seconds

    async def generate_structured(self, *, system: str, prompt: str, schema: type[T]) -> T:
        from google.genai import errors, types

        config = types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_schema=schema,
            temperature=0.2,
        )
        try:
            response = await asyncio.wait_for(
                self._client.aio.models.generate_content(model=self.model, contents=prompt, config=config),
                timeout=self._timeout,
            )
        except TimeoutError as exc:
            raise AIProviderError("Gemini request timed out") from exc
        except errors.APIError as exc:
            # Includes 429 (rate limited) and 5xx. No retry here on purpose: this runs
            # inside a live conversation, so the deterministic fallback is better than
            # making the learner wait through backoff.
            logger.warning("gemini_api_error", extra={"code": getattr(exc, "code", None)})
            raise AIProviderError(f"Gemini API error ({getattr(exc, 'code', 'unknown')})") from exc
        except Exception as exc:  # network, auth-library, SDK or unexpected client errors
            # Every provider failure must surface as AIProviderError, or callers'
            # fallbacks are bypassed and the learner's request fails outright.
            logger.warning("gemini_client_error", extra={"error": type(exc).__name__})
            raise AIProviderError(f"Gemini request failed ({type(exc).__name__})") from exc

        parsed = getattr(response, "parsed", None)
        if isinstance(parsed, schema):
            return parsed
        try:
            return parse_structured(getattr(response, "text", None) or "", schema)
        except (ValueError, ValidationError) as exc:
            raise AIProviderError("Gemini returned output that does not match the schema") from exc


class MockProvider:
    """Deterministic test double. Register a handler per response schema.

    An unregistered schema raises ``AINotConfiguredError`` so callers exercise
    their fallback path — exactly what happens when no API key is configured.
    """

    name = "mock"
    model: str | None = None

    def __init__(self, handlers: dict[type[BaseModel], Callable[[str, str], Any]] | None = None) -> None:
        self.handlers = handlers or {}
        self.calls: list[tuple[str, type[BaseModel]]] = []

    async def generate_structured(self, *, system: str, prompt: str, schema: type[T]) -> T:
        self.calls.append((prompt, schema))
        handler = self.handlers.get(schema)
        if handler is None:
            raise AINotConfiguredError(f"MockProvider has no handler for {schema.__name__}")
        result = handler(system, prompt)
        return result if isinstance(result, schema) else schema.model_validate(result)
