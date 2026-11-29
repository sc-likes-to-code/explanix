"""Live, in-memory state of one learning session.

Runtimes are a cache over persisted records: if the process restarts, the
orchestrator rebuilds a runtime from the database (``SessionRuntime.restore``).
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from uuid import NAMESPACE_URL, uuid5

from app.ai.context import ConversationContext
from app.engines.intervention import InterventionService
from app.engines.listening.listening_engine import ListeningEngine
from app.engines.listening.speaking_clock import SpeakingClock
from app.engines.mastery.mastery_engine import COMPLETE_THRESHOLD
from app.engines.misconception.misconception_engine import MisconceptionTracker
from app.models.records import SessionConceptRecord, SessionRecord
from app.schemas.enums import AssistanceLevel, InterventionState, SessionStatus
from app.schemas.preferences import LearningTimingSettings, TimeoutBehavior
from app.schemas.topics import TopicDetail


def settings_from_record(record: SessionRecord) -> LearningTimingSettings:
    return LearningTimingSettings(
        learning_pace=record.learning_pace,
        thinking_interval_seconds=record.thinking_interval_seconds,
        permission_request_limit=record.permission_request_limit,
        timeout_behavior=TimeoutBehavior(record.timeout_behavior),
    )


def concept_record_id(session_id: str, concept_id: str) -> str:
    """Stable id so repeated upserts never change a row's primary key."""
    return str(uuid5(NAMESPACE_URL, f"explanix:session-concept:{session_id}:{concept_id}"))


@dataclass(slots=True)
class ConceptState:
    concept_id: str
    completeness: float = 0.0
    correctness: float = 1.0
    covered_point_ids: set[str] = field(default_factory=set)
    max_assistance_level: AssistanceLevel | None = None
    skipped: bool = False
    addressed: bool = False
    teach_back_attempts: int = 0
    teach_back_passed: bool = False

    @property
    def complete(self) -> bool:
        return self.completeness >= COMPLETE_THRESHOLD


@dataclass(slots=True)
class SessionRuntime:
    record: SessionRecord
    topic: TopicDetail
    intervention: InterventionService
    listening: ListeningEngine = field(default_factory=ListeningEngine)
    context: ConversationContext = field(default_factory=ConversationContext)
    concepts: dict[str, ConceptState] = field(default_factory=dict)
    misconceptions: MisconceptionTracker = field(default_factory=MisconceptionTracker)
    # Open learner speech segment (transient; closed totals live on record.speaking_seconds).
    speaking: SpeakingClock = field(default_factory=SpeakingClock)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    @property
    def settings(self) -> LearningTimingSettings:
        return settings_from_record(self.record)

    @classmethod
    def create(
        cls, record: SessionRecord, topic: TopicDetail, concepts: list[SessionConceptRecord] | None = None
    ) -> SessionRuntime:
        initial = {
            SessionStatus.PAUSED: InterventionState.PAUSED,
            SessionStatus.COMPLETED: InterventionState.COMPLETED,
        }.get(record.status, InterventionState.LISTENING)
        settings = settings_from_record(record)
        runtime = cls(
            record=record,
            topic=topic,
            intervention=InterventionService(record.id, settings, initial_state=initial),
            context=ConversationContext(session_id=record.id, user_id=record.user_id),
        )
        runtime.concepts = {c.id: ConceptState(concept_id=c.id) for c in topic.concepts}
        for saved in concepts or []:
            if saved.concept_id in runtime.concepts:
                runtime.concepts[saved.concept_id] = ConceptState(
                    concept_id=saved.concept_id,
                    completeness=saved.completeness,
                    correctness=saved.correctness,
                    covered_point_ids=set(saved.covered_point_ids),
                    max_assistance_level=AssistanceLevel(saved.max_assistance_level) if saved.max_assistance_level else None,
                    skipped=saved.skipped,
                    addressed=saved.completeness > 0,
                )
        runtime.refresh_current_concept()
        return runtime

    def refresh_current_concept(self) -> str | None:
        current = next(
            (c.id for c in self.topic.concepts if not self.concepts[c.id].complete and not self.concepts[c.id].skipped),
            None,
        )
        self.record.current_concept_id = current
        self.intervention.set_concept(current)
        return current

    def concept_records(self) -> list[SessionConceptRecord]:
        return [
            SessionConceptRecord(
                id=concept_record_id(self.record.id, state.concept_id),
                session_id=self.record.id,
                user_id=self.record.user_id,
                concept_id=state.concept_id,
                completeness=state.completeness,
                correctness=state.correctness,
                covered_point_ids=sorted(state.covered_point_ids),
                max_assistance_level=state.max_assistance_level.value if state.max_assistance_level else None,
                skipped=state.skipped,
            )
            for state in self.concepts.values()
        ]
