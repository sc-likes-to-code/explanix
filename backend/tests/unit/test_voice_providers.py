"""Unit tests for server-side voice providers (ElevenLabs mocked transport + fallbacks)."""

from __future__ import annotations

import json

import httpx
import pytest

from app.core.config import Settings, VoiceProviderMode
from app.engines.listening.voice_providers import (
    BrowserFallbackSTTProvider,
    BrowserFallbackTTSProvider,
    ElevenLabsSTTProvider,
    ElevenLabsTTSProvider,
    MockSTTProvider,
    MockTTSProvider,
    VoiceNotConfiguredError,
    VoiceProviderConfig,
    VoiceProviderError,
    build_voice_providers,
)


def _config(api_key: str | None = "test-el-key", max_retries: int = 1) -> VoiceProviderConfig:
    return VoiceProviderConfig(
        api_key=api_key,
        base_url="https://api.elevenlabs.io",
        tts_model="eleven_flash_v2_5",
        tts_multilingual_model="eleven_multilingual_v2",
        stt_model="scribe_v2_realtime",
        default_voice_id="voice-en",
        voice_id_hi="voice-hi",
        voice_id_bn="voice-bn",
        timeout_seconds=5.0,
        max_retries=max_retries,
    )


def test_provider_selection_from_settings():
    auto_unconfigured = Settings(_env_file=None, environment="test")
    bundle = build_voice_providers(auto_unconfigured)
    assert isinstance(bundle.tts, BrowserFallbackTTSProvider)
    assert isinstance(bundle.stt, BrowserFallbackSTTProvider)
    assert bundle.capabilities().elevenlabs_configured is False

    auto_configured = Settings(_env_file=None, environment="test", elevenlabs_api_key="el-secret")
    bundle = build_voice_providers(auto_configured)
    assert isinstance(bundle.tts, ElevenLabsTTSProvider)
    assert isinstance(bundle.stt, ElevenLabsSTTProvider)
    assert bundle.capabilities().elevenlabs_configured is True

    mock_settings = Settings(
        _env_file=None,
        environment="test",
        voice_tts_provider=VoiceProviderMode.MOCK,
        voice_stt_provider=VoiceProviderMode.MOCK,
    )
    bundle = build_voice_providers(mock_settings)
    assert isinstance(bundle.tts, MockTTSProvider)
    assert isinstance(bundle.stt, MockSTTProvider)

    with pytest.raises(ValueError, match="ELEVENLABS_API_KEY"):
        Settings(_env_file=None, environment="test", voice_tts_provider=VoiceProviderMode.ELEVENLABS)

    with pytest.raises(ValueError, match="ELEVENLABS_API_KEY"):
        Settings(_env_file=None, environment="test", voice_stt_provider=VoiceProviderMode.ELEVENLABS)


@pytest.mark.asyncio
async def test_elevenlabs_tts_streams_and_selects_language_voice_and_model():
    captured: list[tuple[str, dict[str, str], dict[str, object]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append((str(request.url), dict(request.headers), json.loads(request.content.decode())))
        return httpx.Response(200, content=b"chunk1chunk2", headers={"content-type": "audio/mpeg"})

    provider = ElevenLabsTTSProvider(_config(), transport=httpx.MockTransport(handler))
    audio_en = await provider.synthesize("Hello learner", language="en-US", rate=1.1)
    audio_hi = await provider.synthesize("नमस्ते", language="hi-IN", rate=0.95)

    assert audio_en == b"chunk1chunk2"
    assert audio_hi == b"chunk1chunk2"
    assert "/v1/text-to-speech/voice-en/stream" in captured[0][0]
    assert captured[0][1]["xi-api-key"] == "test-el-key"
    assert captured[0][2]["model_id"] == "eleven_flash_v2_5"
    assert captured[0][2]["language_code"] == "en"

    assert "/v1/text-to-speech/voice-hi/stream" in captured[1][0]
    assert captured[1][2]["model_id"] == "eleven_multilingual_v2"
    assert captured[1][2]["language_code"] == "hi"


@pytest.mark.asyncio
async def test_elevenlabs_tts_retries_transient_503_then_succeeds():
    attempts = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(503, json={"detail": "overloaded"})
        return httpx.Response(200, content=b"ok-audio")

    provider = ElevenLabsTTSProvider(_config(max_retries=1), transport=httpx.MockTransport(handler))
    audio = await provider.synthesize("Try again")
    assert audio == b"ok-audio"
    assert attempts == 2


@pytest.mark.asyncio
async def test_elevenlabs_tts_does_not_retry_auth_error_and_hides_key():
    attempts = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(401, json={"detail": "invalid api key test-el-key"})

    provider = ElevenLabsTTSProvider(_config(max_retries=2), transport=httpx.MockTransport(handler))
    with pytest.raises(VoiceProviderError) as exc_info:
        await provider.synthesize("Hello")
    assert attempts == 1
    assert exc_info.value.code == "voice_auth_or_tier_error"
    assert "test-el-key" not in exc_info.value.message


@pytest.mark.asyncio
async def test_elevenlabs_stt_token_and_tier_error():
    def ok_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/single-use-token/realtime_scribe"
        assert request.headers["xi-api-key"] == "test-el-key"
        return httpx.Response(200, json={"token": "single-use-123"})

    stt = ElevenLabsSTTProvider(_config(), transport=httpx.MockTransport(ok_handler))
    res = await stt.create_realtime_token("bn-IN")
    assert res.token == "single-use-123"
    assert res.language_code == "bn"
    assert res.ws_url == "wss://api.elevenlabs.io/v1/speech-to-text/realtime"

    def tier_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(402, json={"detail": "upgrade required"})

    stt_tier = ElevenLabsSTTProvider(_config(), transport=httpx.MockTransport(tier_handler))
    with pytest.raises(VoiceProviderError) as exc_info:
        await stt_tier.create_realtime_token("en-US")
    assert exc_info.value.code == "voice_quota_exceeded"


@pytest.mark.asyncio
async def test_unconfigured_providers_raise_cleanly():
    tts = ElevenLabsTTSProvider(_config(api_key=None))
    stt = ElevenLabsSTTProvider(_config(api_key=None))
    with pytest.raises(VoiceNotConfiguredError):
        await tts.synthesize("hi")
    with pytest.raises(VoiceNotConfiguredError):
        await stt.create_realtime_token("en-US")


def test_multilingual_capabilities_honest_about_bengali_tts():
    s_flash = Settings(_env_file=None, environment="test", elevenlabs_api_key="k", elevenlabs_tts_model="eleven_flash_v2_5")
    caps_flash = build_voice_providers(s_flash).capabilities()
    bn_flash = next(lang for lang in caps_flash.supported_languages if lang.code == "bn-IN")
    assert bn_flash.stt_supported is True
    assert bn_flash.tts_supported is False

    s_v3 = Settings(_env_file=None, environment="test", elevenlabs_api_key="k", elevenlabs_tts_model="eleven_v3")
    caps_v3 = build_voice_providers(s_v3).capabilities()
    bn_v3 = next(lang for lang in caps_v3.supported_languages if lang.code == "bn-IN")
    assert bn_v3.tts_supported is True
