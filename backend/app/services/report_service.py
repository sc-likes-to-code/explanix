"""Learning report generation from persisted session records.

The report is built from the database, not the live runtime, so it is
identical before and after a process restart.
"""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime

from app.core.errors import NotFoundError
from app.core.security import CurrentUser
from app.database.repository import Repository
from app.engines.mastery.mastery_engine import ConceptMasteryInput, MasteryEngine
from app.models.records import MasteryRecord
from app.schemas.enums import TIMEOUT_AUTO_EXPLAIN, AssistanceLevel, ConceptOutcome, SessionStatus
from app.schemas.learning import (
    ConceptReport,
    InterventionSummary,
    LearningReport,
    MisconceptionReport,
    NextSessionSuggestion,
)
from app.services.session_metrics import active_duration_seconds, speaking_seconds
from app.services.topic_service import TopicService


class ReportService:
    def __init__(self, repo: Repository, topics: TopicService, mastery: MasteryEngine | None = None) -> None:
        self.repo = repo
        self.topics = topics
        self.mastery = mastery or MasteryEngine()

    async def build(self, user: CurrentUser, session_id: str, *, persist_mastery: bool = False) -> LearningReport:
        session = await self.repo.get_session(session_id, user.id)
        if session is None:
            raise NotFoundError("Learning session not found")
        topic = self.topics.get(session.topic_id)
        concept_rows = {c.concept_id: c for c in await self.repo.list_session_concepts(session_id, user.id)}
        misconceptions = await self.repo.list_misconceptions(session_id, user.id)
        interventions = await self.repo.list_intervention_events(session_id, user.id)

        concept_reports: list[ConceptReport] = []
        for concept in topic.concepts:
            row = concept_rows.get(concept.id)
            related = [m for m in misconceptions if m.concept_id == concept.id]
            levels = [AssistanceLevel(row.max_assistance_level)] if row and row.max_assistance_level else []
            item = ConceptMasteryInput(
                concept_id=concept.id,
                completeness=row.completeness if row else 0.0,
                correctness=row.correctness if row else 1.0,
                addressed=bool(row and (row.completeness > 0 or related)),
                assistance_levels=levels,
                misconceptions_detected=len(related),
                misconceptions_self_corrected=sum(1 for m in related if m.resolved_at and not m.resolved_with_assistance),
                misconceptions_open=sum(1 for m in related if m.resolved_at is None),
                skipped=bool(row and row.skipped),
            )
            outcome = self.mastery.classify(item)
            covered = set(row.covered_point_ids) if row else set()
            concept_reports.append(
                ConceptReport(
                    concept_id=concept.id,
                    name=concept.name,
                    outcome=outcome,
                    correctness=round(item.correctness if item.addressed else 0.0, 2),
                    completeness=round(item.completeness, 2),
                    covered_points=[p.text for p in concept.expected_points if p.id in covered],
                    missing_points=[p.text for p in concept.expected_points if p.id not in covered],
                    assistance_levels=levels,
                )
            )

        counts = Counter(c.outcome for c in concept_reports)
        addressed = [c for c in concept_reports if c.outcome != ConceptOutcome.NOT_COVERED]
        definitions = {m.id: m for m in topic.misconceptions}
        level_counts = Counter(str(e.assistance_level) for e in interventions if e.kind == "assistance" and e.assistance_level)
        focus = [
            c.concept_id
            for c in concept_reports
            if c.outcome in (ConceptOutcome.NEEDS_REVISION, ConceptOutcome.NOT_COVERED, ConceptOutcome.EXPLANATION_ASSISTED)
        ]

        now = datetime.now(UTC)
        report = LearningReport(
            session_id=session.id,
            topic_id=topic.id,
            subject=topic.subject,
            topic_name=topic.name,
            duration_seconds=active_duration_seconds(session),
            speaking_seconds=speaking_seconds(session),
            status=session.status,
            concepts=concept_reports,
            outcome_counts={o: counts.get(o, 0) for o in ConceptOutcome},
            misconceptions=[
                MisconceptionReport(
                    concept_id=m.concept_id,
                    statement=definitions[m.misconception_key].statement if m.misconception_key in definitions else m.evidence,
                    correction=definitions[m.misconception_key].correction if m.misconception_key in definitions else "",
                    resolved=m.resolved_at is not None,
                )
                for m in misconceptions
            ],
            interventions=InterventionSummary(
                consent_requests=sum(1 for e in interventions if e.kind == "consent_requested"),
                granted=sum(1 for e in interventions if e.kind == "consent_granted" and e.decision == "yes"),
                declined=sum(1 for e in interventions if e.kind == "consent_denied" and e.decision in ("no", "wait")),
                unanswered=sum(1 for e in interventions if e.kind == "consent_denied" and e.decision == "unanswered"),
                direct_requests=sum(
                    1 for e in interventions if e.kind == "assistance" and e.decision in ("help_me", "explicit_answer_request")
                ),
                auto_explanations=sum(1 for e in interventions if e.kind == "assistance" and e.decision == TIMEOUT_AUTO_EXPLAIN),
                assistance_levels=dict(level_counts),
            ),
            conceptual_correctness=round(sum(c.correctness for c in addressed) / len(addressed), 2) if addressed else 0.0,
            concept_completeness=round(sum(c.completeness for c in concept_reports) / len(concept_reports), 2),
            suggested_next=(
                NextSessionSuggestion(
                    topic_id=topic.id,
                    focus_concept_ids=focus,
                    reason="Revisit these concepts and explain them again without assistance.",
                )
                if focus
                else None
            ),
            generated_at=now,
            extra={
                "learning_metrics": {
                    "independent_recall": counts.get(ConceptOutcome.INDEPENDENT, 0),
                    "self_corrected": counts.get(ConceptOutcome.SELF_CORRECTED, 0),
                    "hint_assisted": counts.get(ConceptOutcome.HINT_ASSISTED, 0),
                    "direct_answer_assisted": sum(
                        1 for c in concept_reports if AssistanceLevel.PARTIAL_EXPLANATION in c.assistance_levels
                    ),
                    "explanation_assisted": counts.get(ConceptOutcome.EXPLANATION_ASSISTED, 0),
                    "needs_revision": counts.get(ConceptOutcome.NEEDS_REVISION, 0),
                    "misconceptions_resolved_independently": sum(
                        1 for m in misconceptions if m.resolved_at is not None and not m.resolved_with_assistance
                    ),
                    "misconceptions_resolved_with_assistance": sum(
                        1 for m in misconceptions if m.resolved_at is not None and m.resolved_with_assistance
                    ),
                    "misconceptions_open": sum(1 for m in misconceptions if m.resolved_at is None),
                }
            },
        )

        # Mastery is recorded once per completed session (idempotent on repeat reads).
        if persist_mastery and session.status == SessionStatus.COMPLETED and session.report is None:
            for c in concept_reports:
                if c.outcome == ConceptOutcome.NOT_COVERED:
                    continue
                await self.repo.upsert_mastery(
                    MasteryRecord(
                        user_id=user.id,
                        topic_id=topic.id,
                        concept_id=c.concept_id,
                        mastery=self.mastery.mastery_score(c.outcome, c.completeness, c.correctness),
                        last_outcome=c.outcome,
                        last_session_id=session.id,
                    )
                )
            session.report = report.model_dump(mode="json")
            await self.repo.update_session(session)
        return report
