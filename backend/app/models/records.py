"""Persistence records — one model per database table (see database/migrations).

Field names match column names exactly so the Supabase repository can
serialise them with ``model_dump(mode="json")``.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field

from app.schemas.enums import ConceptOutcome, InterventionState, MessageRole, SessionStatus


def _uuid() -> str:
    return str(uuid4())


def _now() -> datetime:
    return datetime.now(UTC)


class UserRecord(BaseModel):
    id: str
    email: str | None = None
    display_name: str | None = None
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


class PreferencesRecord(BaseModel):
    user_id: str
    preferred_language: str
    learning_pace: str
    thinking_interval_seconds: int
    permission_request_limit: int
    timeout_behavior: str
    voice: dict[str, Any]
    updated_at: datetime = Field(default_factory=_now)


class SessionRecord(BaseModel):
    id: str = Field(default_factory=_uuid)
    user_id: str
    topic_id: str
    status: SessionStatus = SessionStatus.ACTIVE
    state: InterventionState = InterventionState.LISTENING
    learning_pace: str
    thinking_interval_seconds: int
    permission_request_limit: int
    timeout_behavior: str
    current_concept_id: str | None = None
    paused_seconds: float = 0.0
    paused_at: datetime | None = None
    # Total time the learner was actually speaking (voice activity), in seconds.
    speaking_seconds: float = 0.0
    started_at: datetime = Field(default_factory=_now)
    ended_at: datetime | None = None
    report: dict[str, Any] | None = None
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


class SessionConceptRecord(BaseModel):
    id: str = Field(default_factory=_uuid)
    session_id: str
    user_id: str
    concept_id: str
    completeness: float = 0.0
    correctness: float = 1.0
    covered_point_ids: list[str] = Field(default_factory=list)
    max_assistance_level: int | None = None
    skipped: bool = False
    outcome: ConceptOutcome | None = None
    updated_at: datetime = Field(default_factory=_now)


class RecallEpisodeRecord(BaseModel):
    id: str
    session_id: str
    user_id: str
    concept_id: str | None
    signal: str
    started_at: datetime
    attempts_made: int
    max_assistance_level: int | None
    resolution: str | None
    resolved_at: datetime | None
    thinking_interval_seconds: int
    permission_request_limit: int


class InterventionEventRecord(BaseModel):
    id: str = Field(default_factory=_uuid)
    session_id: str
    user_id: str
    episode_id: str | None
    kind: str  # consent_requested | consent_granted | consent_denied | assistance | timeout
    decision: str | None = None
    source: str | None = None
    assistance_level: int | None = None
    attempt: int | None = None
    message: str | None = None
    occurred_at: datetime = Field(default_factory=_now)


class MisconceptionRecord(BaseModel):
    id: str = Field(default_factory=_uuid)
    session_id: str
    user_id: str
    concept_id: str
    misconception_key: str
    evidence: str
    detected_at: datetime = Field(default_factory=_now)
    resolved_at: datetime | None = None
    resolved_with_assistance: bool | None = None


class MasteryRecord(BaseModel):
    id: str = Field(default_factory=_uuid)
    user_id: str
    topic_id: str
    concept_id: str
    mastery: float
    last_outcome: ConceptOutcome
    sessions_count: int = 1
    last_session_id: str | None = None
    updated_at: datetime = Field(default_factory=_now)


class MessageRecord(BaseModel):
    id: str = Field(default_factory=_uuid)
    session_id: str
    user_id: str
    role: MessageRole
    text: str
    kind: str | None = None
    created_at: datetime = Field(default_factory=_now)


class SessionEventRecord(BaseModel):
    id: str
    session_id: str
    user_id: str
    type: str
    payload: dict[str, Any]
    occurred_at: datetime
