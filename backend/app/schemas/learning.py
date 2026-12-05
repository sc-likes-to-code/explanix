"""Learning session request/response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.schemas.enums import (
    AssistanceLevel,
    ConceptOutcome,
    ConsentDecision,
    ConsentSource,
    InterventionState,
    MessageRole,
    SessionStatus,
)
from app.schemas.events import SessionEvent
from app.schemas.preferences import LearningTimingSettings

# ---- Requests -------------------------------------------------------------------


class CreateSessionRequest(BaseModel):
    topic_id: str = Field(min_length=1, max_length=80)
    # When omitted, the learner's saved preferences are used.
    settings: LearningTimingSettings | None = None


class SpeechSubmission(BaseModel):
    """A transcript segment produced by the STT provider (client- or server-side)."""

    text: str = Field(min_length=1, max_length=4000)
    is_final: bool = True
    confidence: float | None = Field(default=None, ge=0, le=1)
    language: str | None = Field(default=None, max_length=16)


class ConsentSubmission(BaseModel):
    """A learner's answer to a permission request.

    Either an explicit ``decision`` (buttons) or a free-form ``utterance``
    (spoken / typed) must be given. Utterances are interpreted by the
    deterministic ConsentController, never by the LLM.
    """

    decision: ConsentDecision | None = None
    utterance: str | None = Field(default=None, max_length=500)
    source: ConsentSource = ConsentSource.BUTTON

    @model_validator(mode="after")
    def _one_of(self) -> ConsentSubmission:
        if self.decision is None and not (self.utterance and self.utterance.strip()):
            raise ValueError("Provide either 'decision' or a non-empty 'utterance'")
        if self.decision in (ConsentDecision.UNANSWERED, ConsentDecision.UNCLEAR):
            raise ValueError("'unanswered' and 'unclear' are interpretations, not submittable decisions")
        return self


# ---- Evaluation -------------------------------------------------------------------


class ConceptEvaluation(BaseModel):
    concept_id: str
    covered_point_ids: list[str] = Field(default_factory=list)
    missing_point_ids: list[str] = Field(default_factory=list)
    correctness: float = Field(ge=0, le=1)
    completeness: float = Field(ge=0, le=1)
    clarity_score: float = Field(default=1.0, ge=0, le=1)
    relationship_score: float = Field(default=1.0, ge=0, le=1)
    terminology_score: float = Field(default=1.0, ge=0, le=1)


class DetectedMisconception(BaseModel):
    misconception_id: str
    concept_id: str
    evidence: str
    incorrect_claim: str = ""
    underlying_error: str = ""
    correct_understanding: str = ""
    why_incorrect: str = ""
    suggested_remediation: str = ""
    confidence: float = Field(default=0.8, ge=0, le=1)
    severity: str = "medium"


class ExplanationEvaluation(BaseModel):
    source: str = Field(description="'gemini' or 'heuristic'")
    overall_status: str = "incomplete"
    concepts: list[ConceptEvaluation]
    misconceptions: list[DetectedMisconception] = Field(default_factory=list)
    correct_claims: list[str] = Field(default_factory=list)
    incorrect_claims: list[str] = Field(default_factory=list)
    missing_concepts: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.8, ge=0, le=1)
    suggested_socratic_question: str | None = None
    suggested_intervention_type: str = "continue_listening"
    recommended_next_action: str | None = None
    feedback: str | None = None


# ---- Session views -----------------------------------------------------------------


class ConceptProgress(BaseModel):
    concept_id: str
    name: str
    completeness: float = 0.0
    correctness: float = 1.0
    max_assistance_level: AssistanceLevel | None = None
    has_open_misconception: bool = False
    is_current: bool = False


class PendingConsent(BaseModel):
    """The permission request currently awaiting an answer, if any."""

    attempt: int
    attempt_limit: int
    prompt: str
    elapsed_at_request: float


class RecallStatus(BaseModel):
    episode_id: str
    concept_id: str | None
    started_at: datetime
    elapsed_seconds: float
    attempts_made: int
    attempt_limit: int
    thinking_interval_seconds: int
    max_wait_seconds: int
    next_request_in_seconds: float | None
    remaining_seconds: float
    timed_out: bool
    # True while thinking time is on hold because the learner or Explanix is speaking.
    timer_held: bool = False
    # Present only while state is REQUESTING_CONSENT, so a refreshed or reconnected
    # client can show the open request (it is otherwise only sent as an event).
    pending_consent: PendingConsent | None = None


class ConversationMessage(BaseModel):
    id: str
    role: MessageRole
    text: str
    kind: str | None = None
    created_at: datetime


class LearningSession(BaseModel):
    id: str
    user_id: str
    topic_id: str
    subject: str
    topic_name: str
    status: SessionStatus
    state: InterventionState
    settings: LearningTimingSettings
    current_concept_id: str | None
    concepts: list[ConceptProgress]
    recall: RecallStatus | None
    started_at: datetime
    ended_at: datetime | None
    elapsed_seconds: float
    messages: list[ConversationMessage] = Field(default_factory=list)


class SessionSummary(BaseModel):
    id: str
    topic_id: str
    subject: str
    topic_name: str
    status: SessionStatus
    started_at: datetime
    ended_at: datetime | None
    # Active (unpaused) session time; for unfinished sessions, up to the last activity.
    duration_seconds: float
    # Time the learner actually spent speaking.
    speaking_seconds: float = 0.0
    concepts_total: int
    concepts_independent: int
    is_sample: bool = False


class ActionResult(BaseModel):
    session: LearningSession
    events: list[SessionEvent]


class SpeechResult(ActionResult):
    evaluation: ExplanationEvaluation | None = None


class ConsentResult(ActionResult):
    interpreted: ConsentDecision
    granted: bool


class TimelineResponse(BaseModel):
    session_id: str
    events: list[SessionEvent]


# ---- Report --------------------------------------------------------------------------


class ConceptReport(BaseModel):
    concept_id: str
    name: str
    outcome: ConceptOutcome
    correctness: float
    completeness: float
    covered_points: list[str]
    missing_points: list[str]
    assistance_levels: list[AssistanceLevel]


class MisconceptionReport(BaseModel):
    concept_id: str
    statement: str
    correction: str
    resolved: bool


class InterventionSummary(BaseModel):
    consent_requests: int
    granted: int
    declined: int
    unanswered: int = 0
    direct_requests: int
    # Explanations given because T_max passed and the learner's timeout
    # setting is "explain automatically" (not requested by the learner).
    auto_explanations: int = 0
    assistance_levels: dict[str, int]


class NextSessionSuggestion(BaseModel):
    topic_id: str
    focus_concept_ids: list[str]
    reason: str


class LearningReport(BaseModel):
    session_id: str
    topic_id: str
    subject: str
    topic_name: str
    duration_seconds: float
    speaking_seconds: float = 0.0
    status: SessionStatus
    concepts: list[ConceptReport]
    outcome_counts: dict[ConceptOutcome, int]
    misconceptions: list[MisconceptionReport]
    interventions: InterventionSummary
    conceptual_correctness: float
    concept_completeness: float
    suggested_next: NextSessionSuggestion | None
    generated_at: datetime
    is_sample: bool = False
    extra: dict[str, Any] = Field(default_factory=dict)
