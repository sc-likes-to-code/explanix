"""Schemas for server-side voice intelligence endpoints (TTS streaming, STT tokens, capabilities)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class LanguageSupport(BaseModel):
    code: str
    label: str
    tts_supported: bool
    stt_supported: bool
    tts_model: str | None = None
    notes: str | None = None


class VoiceCapabilitiesResponse(BaseModel):
    tts_provider: str
    stt_provider: str
    elevenlabs_configured: bool
    tts_streaming_supported: bool
    stt_realtime_supported: bool
    supported_languages: list[LanguageSupport]
    default_voice_id: str | None = None


class TTSSynthesisRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    language: str = Field(default="en-US", pattern=r"^[a-z]{2,3}(-[A-Z]{2})?$")
    voice_id: str | None = Field(default=None, max_length=120)
    speech_rate: float = Field(default=1.0, ge=0.5, le=2.0)


class STTTokenRequest(BaseModel):
    language: str = Field(default="en-US", pattern=r"^[a-z]{2,3}(-[A-Z]{2})?$")


class STTTokenResponse(BaseModel):
    provider: str
    token: str
    ws_url: str
    model_id: str
    language_code: str | None = None
    expires_in_seconds: int = 900
