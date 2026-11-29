from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from app.schemas.learning import SessionSummary
from app.schemas.topics import TopicSummary


class LearningStats(BaseModel):
    sessions_completed: int
    # Minutes the learner actually spent speaking (one decimal); not session duration.
    minutes_explaining: float
    concepts_explained: int
    independent_recall_rate: float
    consent_respected_rate: float
    streak_days: int


class TopicMastery(BaseModel):
    topic_id: str
    subject: str
    topic_name: str
    mastery: float
    concepts_mastered: int
    concepts_total: int


class RevisionRecommendation(BaseModel):
    topic_id: str
    concept_id: str
    concept_name: str
    reason: str


class DashboardResponse(BaseModel):
    display_name: str | None
    # "live" when every figure comes from persisted records; "sample" when the
    # learner has no history yet and illustrative sample data is shown.
    data_source: Literal["live", "sample"]
    stats: LearningStats
    continue_session: SessionSummary | None
    recent_sessions: list[SessionSummary]
    mastery: list[TopicMastery]
    revision: list[RevisionRecommendation]
    topics: list[TopicSummary]


class AuthSessionResponse(BaseModel):
    user_id: str
    email: str | None
    display_name: str | None
    auth_mode: str
    is_development_user: bool


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    version: str
    environment: str


class DetailedHealthResponse(HealthResponse):
    database_backend: str
    ai_provider: str
    ai_model: str | None
    auth_mode: str
    checks: dict[str, str]
