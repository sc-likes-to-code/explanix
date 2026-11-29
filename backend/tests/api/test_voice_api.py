"""API tests for voice capabilities, TTS streaming, and STT token endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.ai.provider import MockProvider
from app.core.config import Settings, VoiceProviderMode
from app.core.container import build_container
from app.database.memory_repository import InMemoryRepository
from app.main import create_app


def test_voice_capabilities_and_unconfigured_fallback(client: TestClient):
    r = client.get("/api/v1/voice/capabilities")
    assert r.status_code == 200
    body = r.json()
    assert body["tts_provider"] == "browser"
    assert body["stt_provider"] == "browser"
    assert body["elevenlabs_configured"] is False
    assert body["tts_streaming_supported"] is False
    assert body["stt_realtime_supported"] is False

    # Synthesizing or requesting a token when unconfigured returns 503 cleanly.
    tts_res = client.post("/api/v1/voice/tts", json={"text": "Hello", "language": "en-US"})
    assert tts_res.status_code == 503
    assert tts_res.json()["error"]["code"] == "voice_not_configured"

    stt_res = client.post("/api/v1/voice/stt/token", json={"language": "en-US"})
    assert stt_res.status_code == 503
    assert stt_res.json()["error"]["code"] == "voice_not_configured"

    health = client.get("/api/v1/health").json()
    assert health["checks"]["voice_tts"] == "browser_fallback"
    assert health["checks"]["voice_stt"] == "browser_fallback"


def test_voice_endpoints_with_mock_providers():
    settings = Settings(
        _env_file=None,
        environment="test",
        auth_mode="development",
        voice_tts_provider=VoiceProviderMode.MOCK,
        voice_stt_provider=VoiceProviderMode.MOCK,
    )
    container = build_container(settings, repo=InMemoryRepository(), provider=MockProvider())
    app = create_app(settings=settings, container=container)
    with TestClient(app) as client:
        caps = client.get("/api/v1/voice/capabilities").json()
        assert caps["tts_provider"] == "mock"
        assert caps["stt_provider"] == "mock"
        assert caps["tts_streaming_supported"] is True
        assert caps["stt_realtime_supported"] is True

        tts_res = client.post(
            "/api/v1/voice/tts",
            json={"text": "Take your time.", "language": "hi-IN", "speech_rate": 1.05},
        )
        assert tts_res.status_code == 200
        assert tts_res.headers["content-type"].startswith("audio/mpeg")
        assert tts_res.headers["x-voice-provider"] == "mock"
        assert tts_res.content == b"ID3MOCKAUDIO"

        stt_res = client.post("/api/v1/voice/stt/token", json={"language": "bn-IN"})
        assert stt_res.status_code == 200
        token_body = stt_res.json()
        assert token_body["token"] == "mock-scribe-token"
        assert token_body["language_code"] == "bn"
        assert token_body["model_id"] == "scribe_v2_realtime"
