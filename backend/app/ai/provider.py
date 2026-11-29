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

    def __init__(
        self,
        api_key: str,
        model: str,
        timeout_seconds: float = 20.0,
        *,
        max_retries: int = 1,
    ) -> None:
        from google import genai  # imported lazily so tests never need the SDK configured

        self._client = genai.Client(api_key=api_key)
        self.model = model
        self._timeout = timeout_seconds
        self._max_retries = max(0, max_retries)

    async def generate_structured(self, *, system: str, prompt: str, schema: type[T]) -> T:
        from google.genai import errors, types

        config = types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_schema=schema,
            temperature=0.2,
        )
        attempts = self._max_retries + 1
        last_exc: AIProviderError | None = None
        for attempt in range(attempts):
            try:
                response = await asyncio.wait_for(
                    self._client.aio.models.generate_content(model=self.model, contents=prompt, config=config),
                    timeout=self._timeout,
                )
            except TimeoutError as exc:
                last_exc = AIProviderError("Gemini request timed out")
                if attempt + 1 < attempts:
                    await asyncio.sleep(0.2 * (attempt + 1))
                    continue
                raise last_exc from exc
            except errors.APIError as exc:
                code = getattr(exc, "code", None)
                logger.warning("gemini_api_error", extra={"code": code, "attempt": attempt + 1})
                retryable = code == 429 or (isinstance(code, int) and code >= 500)
                last_exc = AIProviderError(f"Gemini API error ({code or 'unknown'})")
                if retryable and attempt + 1 < attempts:
                    await asyncio.sleep(0.25 * (attempt + 1))
                    continue
                raise last_exc from exc
            except Exception as exc:  # network, auth-library, SDK or unexpected client errors
                logger.warning("gemini_client_error", extra={"error": type(exc).__name__, "attempt": attempt + 1})
                last_exc = AIProviderError(f"Gemini request failed ({type(exc).__name__})")
                if isinstance(exc, (ConnectionError, OSError)) and attempt + 1 < attempts:
                    await asyncio.sleep(0.2 * (attempt + 1))
                    continue
                raise last_exc from exc

            parsed = getattr(response, "parsed", None)
            if isinstance(parsed, schema):
                return parsed
            try:
                return parse_structured(getattr(response, "text", None) or "", schema)
            except (ValueError, ValidationError) as exc:
                raise AIProviderError("Gemini returned output that does not match the schema") from exc

        assert last_exc is not None
        raise last_exc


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
