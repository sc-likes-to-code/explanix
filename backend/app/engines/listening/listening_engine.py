"""Intelligent Listening Engine (foundation).

Today it assembles transcript segments from any STT provider into an ordered
transcript. The provider-independent interfaces for server-side VAD, STT and
TTS live alongside it so the next stage can plug real providers in without
touching the orchestrator. See docs/voice-architecture.md.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol
from uuid import uuid4


@dataclass(frozen=True, slots=True)
class TranscriptSegment:
    id: str
    text: str
    is_final: bool
    received_at: datetime
    confidence: float | None = None


@dataclass(slots=True)
class TranscriptBuffer:
    segments: list[TranscriptSegment] = field(default_factory=list)
    partial: str = ""

    def add(self, text: str, is_final: bool, now: datetime, confidence: float | None = None) -> TranscriptSegment:
        text = " ".join(text.split())
        segment = TranscriptSegment(id=str(uuid4()), text=text, is_final=is_final, received_at=now, confidence=confidence)
        if is_final:
            self.segments.append(segment)
            self.partial = ""
        else:
            self.partial = text
        return segment

    @property
    def full_text(self) -> str:
        return " ".join(s.text for s in self.segments)


class ListeningEngine:
    def __init__(self) -> None:
        self.buffer = TranscriptBuffer()

    def accept(self, text: str, is_final: bool, now: datetime, confidence: float | None = None) -> TranscriptSegment:
        return self.buffer.add(text, is_final, now, confidence)


# ---- Provider interfaces (implemented in the next stage) -----------------------


class VoiceActivityDetector(Protocol):
    """Frame-level speech detection (Silero VAD / WebRTC VAD)."""

    sample_rate: int

    def is_speech(self, pcm16_frame: bytes) -> bool: ...


class SpeechToTextProvider(Protocol):
    name: str

    def transcribe_stream(self, audio: AsyncIterator[bytes], language: str) -> AsyncIterator[TranscriptSegment]: ...


SpeechRecognitionProvider = SpeechToTextProvider


class TextToSpeechProvider(Protocol):
    name: str

    async def synthesize(self, text: str, voice: str | None, rate: float) -> bytes: ...
