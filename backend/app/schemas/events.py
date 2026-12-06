"""Session events: the contract shared by the orchestrator, the WebSocket
channel, the timeline endpoint and the ``session_events`` table.

Every server→client WebSocket message is a ``SessionEvent``. Payload shapes
per event type are declared below and mirrored in
``frontend/src/types/events.ts``.
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field

from app.schemas.enums import AssistanceLevel, ConsentDecision, InterventionState, RecallSignalKind


class SessionEventType(str, Enum):
    STUDENT_SPEECH_STARTED = "STUDENT_SPEECH_STARTED"
    STUDENT_SPEECH_ENDED = "STUDENT_SPEECH_ENDED"
    TRANSCRIPT_UPDATED = "TRANSCRIPT_UPDATED"
    RECALL_DETECTED = "RECALL_DETECTED"
    CONSENT_REQUESTED = "CONSENT_REQUESTED"
    CONSENT_GRANTED = "CONSENT_GRANTED"
    CONSENT_DENIED = "CONSENT_DENIED"
    INTERVENTION_STARTED = "INTERVENTION_STARTED"
    INTERVENTION_COMPLETED = "INTERVENTION_COMPLETED"
    MISCONCEPTION_DETECTED = "MISCONCEPTION_DETECTED"
    SESSION_PAUSED = "SESSION_PAUSED"
    SESSION_RESUMED = "SESSION_RESUMED"
    SESSION_COMPLETED = "SESSION_COMPLETED"
    # Additional events required by the UI.
    STATE_CHANGED = "STATE_CHANGED"
    RECALL_TIMEOUT = "RECALL_TIMEOUT"
    EVALUATION_UPDATED = "EVALUATION_UPDATED"
    ASSISTANT_MESSAGE = "ASSISTANT_MESSAGE"
    CONCEPT_ADVANCED = "CONCEPT_ADVANCED"
    ERROR = "ERROR"


class SessionEvent(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    type: SessionEventType
    session_id: str
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    payload: dict[str, Any] = Field(default_factory=dict)


# ---- Typed payloads (documentation + construction helpers) -------------------


class StateChangedPayload(BaseModel):
    previous: InterventionState
    current: InterventionState
    reason: str


class TranscriptUpdatedPayload(BaseModel):
    message_id: str
    text: str
    is_final: bool
    full_transcript_chars: int


class RecallDetectedPayload(BaseModel):
    episode_id: str
    concept_id: str | None
    signal: RecallSignalKind
    confidence: float


class ConsentRequestedPayload(BaseModel):
    episode_id: str
    attempt: int
    attempt_limit: int
    elapsed_seconds: float
    max_wait_seconds: int
    remaining_seconds: float
    prompt: str


class ConsentResolvedPayload(BaseModel):
    episode_id: str
    decision: ConsentDecision
    source: str
    utterance: str | None = None


class InterventionPayload(BaseModel):
    episode_id: str
    concept_id: str | None
    level: AssistanceLevel
    message: str | None = None


class MisconceptionDetectedPayload(BaseModel):
    misconception_id: str
    concept_id: str
    statement: str
    correction: str
    evidence: str


class RecallTimeoutPayload(BaseModel):
    episode_id: str
    behavior: str
    elapsed_seconds: float


class AssistantMessagePayload(BaseModel):
    message_id: str
    text: str
    kind: Literal[
        "consent_request",
        "scaffold",  # older messages, before the level was recorded
        "scaffold_socratic",
        "scaffold_hint",
        "scaffold_partial",
        "scaffold_full",
        "teach_back_prompt",
        "feedback",
        "system",
    ]
    speak: bool = True


def make_event(session_id: str, event_type: SessionEventType, payload: BaseModel | dict[str, Any] | None = None) -> SessionEvent:
    if isinstance(payload, BaseModel):
        data = payload.model_dump(mode="json")
    else:
        data = payload or {}
    return SessionEvent(type=event_type, session_id=session_id, payload=data)


# ---- Client → server WebSocket messages --------------------------------------


class ClientMessageType(str, Enum):
    AUTH = "AUTH"
    SPEECH_STARTED = "SPEECH_STARTED"
    SPEECH_ENDED = "SPEECH_ENDED"
    # Explanix's own voice output (client TTS) started / ended or was interrupted.
    ASSISTANT_SPEECH_STARTED = "ASSISTANT_SPEECH_STARTED"
    ASSISTANT_SPEECH_ENDED = "ASSISTANT_SPEECH_ENDED"
    TRANSCRIPT = "TRANSCRIPT"
    CONSENT = "CONSENT"
    PING = "PING"


class ClientMessage(BaseModel):
    type: ClientMessageType
    token: str | None = None
    text: str | None = Field(default=None, max_length=4000)
    is_final: bool = True
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    language: str | None = Field(default=None, pattern=r"^[a-z]{2,3}(-[A-Z]{2})?$")
    interrupted: bool = False
    decision: ConsentDecision | None = None
    utterance: str | None = Field(default=None, max_length=500)
