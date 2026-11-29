"""Server-side voice providers (ElevenLabs primary + explicit fallback/mock doubles).

API keys live strictly on the backend. ElevenLabs TTS streams audio through
the backend endpoint, and ElevenLabs Scribe Realtime STT uses short-lived
single-use tokens minted by the backend so the API key never reaches the
browser.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass

import httpx

from app.core.config import Settings, VoiceProviderMode
from app.core.errors import AppError
from app.core.logging import get_logger
from app.schemas.voice import LanguageSupport, STTTokenResponse, VoiceCapabilitiesResponse

logger = get_logger(__name__)

# ElevenLabs Flash v2.5 / Multilingual v2 officially support English and Hindi;
# Bengali TTS requires Eleven v3/v4 models. Scribe Realtime STT supports all three.
_ELEVENLABS_V3_MODELS = ("eleven_v3", "eleven_v4", "eleven_v4_turbo")


class VoiceProviderError(AppError):
    """Raised when an upstream voice provider fails or is unavailable."""

    status_code = 502
    code = "voice_provider_error"

    def __init__(
        self,
        message: str = "Voice provider is unavailable",
        *,
        status_code: int = 502,
        code: str = "voice_provider_error",
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.retryable = retryable


class VoiceNotConfiguredError(VoiceProviderError):
    """Raised when server-side voice credentials are not configured."""

    status_code = 503
    code = "voice_not_configured"

    def __init__(self, message: str = "Server-side voice provider is not configured") -> None:
        super().__init__(message, status_code=503, code="voice_not_configured", retryable=False)


def normalize_language_code(language: str) -> str:
    """Convert BCP-47 tag (e.g. 'hi-IN', 'bn-BD') to ISO-639-1 ('hi', 'bn')."""
    return language.split("-", 1)[0].lower()


def _supports_bengali_tts(model_id: str) -> bool:
    lowered = model_id.lower()
    return any(lowered.startswith(prefix) for prefix in _ELEVENLABS_V3_MODELS)


def build_language_support(
    *,
    elevenlabs_configured: bool,
    tts_model: str,
) -> list[LanguageSupport]:
    """Return honest capability matrix for Explanix's supported languages."""
    bn_tts = elevenlabs_configured and _supports_bengali_tts(tts_model)
    return [
        LanguageSupport(
            code="en-US",
            label="English (US)",
            tts_supported=elevenlabs_configured,
            stt_supported=elevenlabs_configured,
            tts_model=tts_model if elevenlabs_configured else None,
        ),
        LanguageSupport(
            code="en-GB",
            label="English (UK)",
            tts_supported=elevenlabs_configured,
            stt_supported=elevenlabs_configured,
            tts_model=tts_model if elevenlabs_configured else None,
        ),
        LanguageSupport(
            code="en-IN",
            label="English (India)",
            tts_supported=elevenlabs_configured,
            stt_supported=elevenlabs_configured,
            tts_model=tts_model if elevenlabs_configured else None,
        ),
        LanguageSupport(
            code="hi-IN",
            label="Hindi",
            tts_supported=elevenlabs_configured,
            stt_supported=elevenlabs_configured,
            tts_model=tts_model if elevenlabs_configured else None,
        ),
        LanguageSupport(
            code="bn-IN",
            label="Bengali (India)",
            tts_supported=bn_tts,
            stt_supported=elevenlabs_configured,
            tts_model=tts_model if bn_tts else None,
            notes=None
            if bn_tts
            else "ElevenLabs Bengali TTS requires eleven_v3/eleven_v4; falls back to browser TTS when unavailable.",
        ),
        LanguageSupport(
            code="bn-BD",
            label="Bengali (Bangladesh)",
            tts_supported=bn_tts,
            stt_supported=elevenlabs_configured,
            tts_model=tts_model if bn_tts else None,
            notes=None
            if bn_tts
            else "ElevenLabs Bengali TTS requires eleven_v3/eleven_v4; falls back to browser TTS when unavailable.",
        ),
    ]


@dataclass(slots=True)
class VoiceProviderConfig:
    api_key: str | None
    base_url: str
    tts_model: str
    tts_multilingual_model: str
    stt_model: str
    default_voice_id: str
    voice_id_hi: str | None
    voice_id_bn: str | None
    timeout_seconds: float
    max_retries: int


class ElevenLabsTTSProvider:
    """ElevenLabs streaming TTS adapter using httpx.AsyncClient."""

    name = "elevenlabs"

    def __init__(
        self,
        config: VoiceProviderConfig,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.config = config
        self._transport = transport

    @property
    def is_configured(self) -> bool:
        return bool(self.config.api_key)

    def resolve_voice_id(self, language: str, requested_voice_id: str | None = None) -> str:
        if requested_voice_id:
            return requested_voice_id
        iso = normalize_language_code(language)
        if iso == "hi" and self.config.voice_id_hi:
            return self.config.voice_id_hi
        if iso == "bn" and self.config.voice_id_bn:
            return self.config.voice_id_bn
        return self.config.default_voice_id

    def resolve_model_id(self, language: str) -> str:
        iso = normalize_language_code(language)
        if iso in ("hi", "bn") and self.config.tts_multilingual_model:
            return self.config.tts_multilingual_model
        return self.config.tts_model

    async def synthesize_stream(
        self,
        text: str,
        *,
        language: str = "en-US",
        voice: str | None = None,
        rate: float = 1.0,
    ) -> AsyncIterator[bytes]:
        if not self.config.api_key:
            raise VoiceNotConfiguredError("ELEVENLABS_API_KEY is not configured")

        voice_id = self.resolve_voice_id(language, voice)
        model_id = self.resolve_model_id(language)
        iso = normalize_language_code(language)
        url = f"{self.config.base_url}/v1/text-to-speech/{voice_id}/stream"
        headers = {
            "xi-api-key": self.config.api_key,
            "Accept": "audio/mpeg",
            "Content-Type": "application/json",
        }
        payload: dict[str, object] = {
            "text": text,
            "model_id": model_id,
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.75,
                "speed": max(0.7, min(1.2, rate)),
            },
        }
        if iso in ("en", "hi", "bn"):
            payload["language_code"] = iso

        attempts = self.config.max_retries + 1
        last_error: VoiceProviderError | None = None
        for attempt in range(attempts):
            try:
                async with httpx.AsyncClient(
                    timeout=self.config.timeout_seconds,
                    transport=self._transport,
                ) as client:
                    async with client.stream("POST", url, headers=headers, json=payload) as response:
                        if response.status_code >= 400:
                            await response.aread()
                            err = _map_elevenlabs_http_error(response.status_code, "TTS")
                            if err.retryable and attempt + 1 < attempts:
                                last_error = err
                                await asyncio.sleep(0.25 * (attempt + 1))
                                continue
                            raise err
                        async for chunk in response.aiter_bytes():
                            if chunk:
                                yield chunk
                        return
            except VoiceProviderError:
                raise
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                logger.warning("elevenlabs_tts_transport_error", extra={"attempt": attempt + 1, "error": str(exc)})
                last_error = VoiceProviderError(
                    "ElevenLabs TTS request timed out or failed to connect",
                    status_code=504 if isinstance(exc, httpx.TimeoutException) else 502,
                    retryable=True,
                )
                if attempt + 1 < attempts:
                    await asyncio.sleep(0.25 * (attempt + 1))
                    continue
                raise last_error from exc
        if last_error is not None:
            raise last_error

    async def synthesize(self, text: str, voice: str | None = None, rate: float = 1.0, language: str = "en-US") -> bytes:
        chunks: list[bytes] = []
        async for chunk in self.synthesize_stream(text, language=language, voice=voice, rate=rate):
            chunks.append(chunk)
        return b"".join(chunks)


class ElevenLabsSTTProvider:
    """ElevenLabs Scribe Realtime STT token issuer."""

    name = "elevenlabs-scribe"

    def __init__(
        self,
        config: VoiceProviderConfig,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.config = config
        self._transport = transport

    @property
    def is_configured(self) -> bool:
        return bool(self.config.api_key)

    async def create_realtime_token(self, language: str = "en-US") -> STTTokenResponse:
        if not self.config.api_key:
            raise VoiceNotConfiguredError("ELEVENLABS_API_KEY is not configured")

        url = f"{self.config.base_url}/v1/single-use-token/realtime_scribe"
        headers = {
            "xi-api-key": self.config.api_key,
            "Accept": "application/json",
        }
        attempts = self.config.max_retries + 1
        last_error: VoiceProviderError | None = None
        for attempt in range(attempts):
            try:
                async with httpx.AsyncClient(
                    timeout=self.config.timeout_seconds,
                    transport=self._transport,
                ) as client:
                    response = await client.post(url, headers=headers)
                if response.status_code >= 400:
                    err = _map_elevenlabs_http_error(response.status_code, "STT token")
                    if err.retryable and attempt + 1 < attempts:
                        last_error = err
                        await asyncio.sleep(0.25 * (attempt + 1))
                        continue
                    raise err
                data = response.json()
                token = data.get("token")
                if not isinstance(token, str) or not token:
                    raise VoiceProviderError("ElevenLabs returned an invalid single-use token", status_code=502)
                iso = normalize_language_code(language)
                ws_base = self.config.base_url.replace("https://", "wss://").replace("http://", "ws://")
                return STTTokenResponse(
                    provider=self.name,
                    token=token,
                    ws_url=f"{ws_base}/v1/speech-to-text/realtime",
                    model_id=self.config.stt_model,
                    language_code=iso if iso in ("en", "hi", "bn") else None,
                    expires_in_seconds=900,
                )
            except VoiceProviderError:
                raise
            except (httpx.TimeoutException, httpx.TransportError, ValueError) as exc:
                logger.warning("elevenlabs_stt_token_error", extra={"attempt": attempt + 1, "error": str(exc)})
                last_error = VoiceProviderError(
                    "ElevenLabs STT token request failed",
                    status_code=504 if isinstance(exc, httpx.TimeoutException) else 502,
                    retryable=True,
                )
                if attempt + 1 < attempts:
                    await asyncio.sleep(0.25 * (attempt + 1))
                    continue
                raise last_error from exc
        assert last_error is not None
        raise last_error


class BrowserFallbackTTSProvider:
    name = "browser"
    is_configured = False

    async def synthesize_stream(
        self,
        text: str,
        *,
        language: str = "en-US",
        voice: str | None = None,
        rate: float = 1.0,
    ) -> AsyncIterator[bytes]:
        raise VoiceNotConfiguredError("Server-side TTS is not configured; browser TTS fallback is active")
        yield b""  # pragma: no cover

    async def synthesize(self, text: str, voice: str | None = None, rate: float = 1.0, language: str = "en-US") -> bytes:
        raise VoiceNotConfiguredError("Server-side TTS is not configured; browser TTS fallback is active")


class BrowserFallbackSTTProvider:
    name = "browser"
    is_configured = False

    async def create_realtime_token(self, language: str = "en-US") -> STTTokenResponse:
        raise VoiceNotConfiguredError("Server-side STT is not configured; browser STT fallback is active")


class MockTTSProvider:
    """Deterministic offline TTS double for automated tests."""

    name = "mock"
    is_configured = True

    def __init__(self, audio_bytes: bytes = b"ID3MOCKAUDIO") -> None:
        self.audio_bytes = audio_bytes
        self.calls: list[dict[str, object]] = []

    async def synthesize_stream(
        self,
        text: str,
        *,
        language: str = "en-US",
        voice: str | None = None,
        rate: float = 1.0,
    ) -> AsyncIterator[bytes]:
        self.calls.append({"text": text, "language": language, "voice": voice, "rate": rate})
        yield self.audio_bytes

    async def synthesize(self, text: str, voice: str | None = None, rate: float = 1.0, language: str = "en-US") -> bytes:
        self.calls.append({"text": text, "language": language, "voice": voice, "rate": rate})
        return self.audio_bytes


class MockSTTProvider:
    """Deterministic offline STT double for automated tests."""

    name = "mock"
    is_configured = True

    def __init__(self, token: str = "mock-scribe-token") -> None:
        self.token = token
        self.calls: list[str] = []

    async def create_realtime_token(self, language: str = "en-US") -> STTTokenResponse:
        self.calls.append(language)
        return STTTokenResponse(
            provider=self.name,
            token=self.token,
            ws_url="wss://mock.elevenlabs.local/v1/speech-to-text/realtime",
            model_id="scribe_v2_realtime",
            language_code=normalize_language_code(language),
            expires_in_seconds=900,
        )


def _map_elevenlabs_http_error(status_code: int, operation: str) -> VoiceProviderError:
    if status_code in (401, 403):
        return VoiceProviderError(
            f"ElevenLabs {operation} rejected credentials or subscription tier",
            status_code=502,
            code="voice_auth_or_tier_error",
            retryable=False,
        )
    if status_code == 402:
        return VoiceProviderError(
            f"ElevenLabs {operation} requires an upgraded plan or quota",
            status_code=503,
            code="voice_quota_exceeded",
            retryable=False,
        )
    if status_code == 429:
        return VoiceProviderError(
            f"ElevenLabs {operation} rate limit exceeded",
            status_code=429,
            code="voice_rate_limited",
            retryable=True,
        )
    if status_code >= 500:
        return VoiceProviderError(
            f"ElevenLabs {operation} upstream error ({status_code})",
            status_code=502,
            code="voice_upstream_error",
            retryable=True,
        )
    return VoiceProviderError(
        f"ElevenLabs {operation} request failed ({status_code})",
        status_code=502,
        code="voice_request_failed",
        retryable=False,
    )


@dataclass(slots=True)
class VoiceServiceBundle:
    tts: ElevenLabsTTSProvider | BrowserFallbackTTSProvider | MockTTSProvider
    stt: ElevenLabsSTTProvider | BrowserFallbackSTTProvider | MockSTTProvider
    tts_model: str
    default_voice_id: str | None

    def capabilities(self) -> VoiceCapabilitiesResponse:
        el_tts = isinstance(self.tts, ElevenLabsTTSProvider) and self.tts.is_configured
        el_stt = isinstance(self.stt, ElevenLabsSTTProvider) and self.stt.is_configured
        return VoiceCapabilitiesResponse(
            tts_provider=self.tts.name,
            stt_provider=self.stt.name,
            elevenlabs_configured=el_tts or el_stt,
            tts_streaming_supported=self.tts.is_configured,
            stt_realtime_supported=self.stt.is_configured,
            supported_languages=build_language_support(
                elevenlabs_configured=el_tts or el_stt,
                tts_model=self.tts_model,
            ),
            default_voice_id=self.default_voice_id if self.tts.is_configured else None,
        )


def build_voice_providers(
    settings: Settings,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> VoiceServiceBundle:
    tts_config = VoiceProviderConfig(
        api_key=settings.effective_tts_api_key,
        base_url=settings.elevenlabs_base_url,
        tts_model=settings.elevenlabs_tts_model,
        tts_multilingual_model=settings.elevenlabs_tts_multilingual_model,
        stt_model=settings.elevenlabs_stt_model,
        default_voice_id=settings.elevenlabs_voice_id,
        voice_id_hi=settings.elevenlabs_voice_id_hi,
        voice_id_bn=settings.elevenlabs_voice_id_bn,
        timeout_seconds=settings.elevenlabs_timeout_seconds,
        max_retries=settings.elevenlabs_max_retries,
    )
    stt_config = VoiceProviderConfig(
        api_key=settings.effective_stt_api_key,
        base_url=settings.elevenlabs_base_url,
        tts_model=settings.elevenlabs_tts_model,
        tts_multilingual_model=settings.elevenlabs_tts_multilingual_model,
        stt_model=settings.elevenlabs_stt_model,
        default_voice_id=settings.elevenlabs_voice_id,
        voice_id_hi=settings.elevenlabs_voice_id_hi,
        voice_id_bn=settings.elevenlabs_voice_id_bn,
        timeout_seconds=settings.elevenlabs_timeout_seconds,
        max_retries=settings.elevenlabs_max_retries,
    )

    if settings.voice_tts_provider == VoiceProviderMode.MOCK:
        tts: ElevenLabsTTSProvider | BrowserFallbackTTSProvider | MockTTSProvider = MockTTSProvider()
    elif settings.voice_tts_provider == VoiceProviderMode.BROWSER:
        tts = BrowserFallbackTTSProvider()
    elif settings.voice_tts_provider == VoiceProviderMode.ELEVENLABS or settings.effective_tts_api_key:
        tts = ElevenLabsTTSProvider(tts_config, transport=transport)
    else:
        tts = BrowserFallbackTTSProvider()

    if settings.voice_stt_provider == VoiceProviderMode.MOCK:
        stt: ElevenLabsSTTProvider | BrowserFallbackSTTProvider | MockSTTProvider = MockSTTProvider()
    elif settings.voice_stt_provider == VoiceProviderMode.BROWSER:
        stt = BrowserFallbackSTTProvider()
    elif settings.voice_stt_provider == VoiceProviderMode.ELEVENLABS or settings.effective_stt_api_key:
        stt = ElevenLabsSTTProvider(stt_config, transport=transport)
    else:
        stt = BrowserFallbackSTTProvider()

    return VoiceServiceBundle(
        tts=tts,
        stt=stt,
        tts_model=settings.elevenlabs_tts_model,
        default_voice_id=settings.elevenlabs_voice_id,
    )
