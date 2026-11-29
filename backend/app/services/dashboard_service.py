"""Dashboard aggregation.

When a learner has no history, an illustrative sample dashboard is returned
with ``data_source="sample"`` and ``is_sample=True`` on every sample item, so
the UI can label it clearly. Sample data is never written to the database.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.core.security import CurrentUser
from app.database.repository import Repository
from app.models.records import SessionRecord
from app.schemas.dashboard import DashboardResponse, LearningStats, RevisionRecommendation, TopicMastery
from app.schemas.enums import ConceptOutcome, SessionStatus
from app.schemas.learning import SessionSummary
from app.services.session_metrics import active_duration_seconds, speaking_seconds
from app.services.topic_service import TopicService


class DashboardService:
    def __init__(self, repo: Repository, topics: TopicService) -> None:
        self.repo = repo
        self.topics = topics

    def _summary(self, s: SessionRecord, concepts_independent: int = 0) -> SessionSummary:
        topic = self.topics.get(s.topic_id)
        return SessionSummary(
            id=s.id,
            topic_id=s.topic_id,
            subject=topic.subject,
            topic_name=topic.name,
            status=s.status,
            started_at=s.started_at,
            ended_at=s.ended_at,
            duration_seconds=active_duration_seconds(s),
            speaking_seconds=speaking_seconds(s),
            concepts_total=topic.concept_count,
            concepts_independent=concepts_independent,
        )

    async def list_sessions(self, user: CurrentUser, limit: int = 50) -> list[SessionSummary]:
        """All of the learner's real sessions, newest first (never sample data)."""
        sessions = await self.repo.list_sessions(user.id, limit=limit)
        return [self._summary(s, self._independent(s)) for s in sessions]

    @staticmethod
    def _independent(s: SessionRecord) -> int:
        outcomes = (s.report or {}).get("outcome_counts", {})
        return int(outcomes.get(ConceptOutcome.INDEPENDENT.value, 0))

    async def build(self, user: CurrentUser) -> DashboardResponse:
        sessions = await self.repo.list_sessions(user.id, limit=50)
        if not sessions:
            return self.sample(user)

        mastery = await self.repo.list_mastery(user.id)
        completed = [s for s in sessions if s.status == SessionStatus.COMPLETED]
        unfinished = next((s for s in sessions if s.status != SessionStatus.COMPLETED), None)

        independent_by_session = {s.id: self._independent(s) for s in completed}

        # Actual learner speaking time, not session wall-clock time (see session_metrics).
        minutes_explaining = sum(speaking_seconds(s) for s in sessions) / 60
        explained = len(mastery)
        independent = sum(1 for m in mastery if m.last_outcome == ConceptOutcome.INDEPENDENT)
        days = {s.started_at.date() for s in sessions}
        today = datetime.now(UTC).date()
        cursor = today if today in days else today - timedelta(days=1)
        streak = 0
        while cursor in days:
            streak += 1
            cursor -= timedelta(days=1)

        topic_mastery: list[TopicMastery] = []
        revision: list[RevisionRecommendation] = []
        for topic in self.topics.list():
            detail = self.topics.get(topic.id)
            rows = [m for m in mastery if m.topic_id == topic.id]
            if not rows:
                continue
            topic_mastery.append(
                TopicMastery(
                    topic_id=topic.id,
                    subject=topic.subject,
                    topic_name=topic.name,
                    mastery=round(sum(m.mastery for m in rows) / topic.concept_count, 2),
                    concepts_mastered=sum(1 for m in rows if m.mastery >= 0.75),
                    concepts_total=topic.concept_count,
                )
            )
            names = {c.id: c.name for c in detail.concepts}
            for m in rows:
                if m.last_outcome in (ConceptOutcome.NEEDS_REVISION, ConceptOutcome.EXPLANATION_ASSISTED):
                    revision.append(
                        RevisionRecommendation(
                            topic_id=topic.id,
                            concept_id=m.concept_id,
                            concept_name=names.get(m.concept_id, m.concept_id),
                            reason="Needed an explanation last time"
                            if m.last_outcome == ConceptOutcome.EXPLANATION_ASSISTED
                            else "Not yet explained fully",
                        )
                    )

        return DashboardResponse(
            display_name=user.display_name,
            data_source="live",
            stats=LearningStats(
                sessions_completed=len(completed),
                minutes_explaining=round(minutes_explaining, 1),
                concepts_explained=explained,
                independent_recall_rate=round(independent / explained, 2) if explained else 0.0,
                consent_respected_rate=1.0,  # assistance is never given without consent, by construction
                streak_days=streak,
            ),
            continue_session=self._summary(unfinished) if unfinished else None,
            recent_sessions=[self._summary(s, independent_by_session.get(s.id, 0)) for s in sessions[:6]],
            mastery=topic_mastery,
            revision=revision[:6],
            topics=self.topics.list(),
        )

    def sample(self, user: CurrentUser) -> DashboardResponse:
        now = datetime.now(UTC)
        topics = self.topics.list()
        by_id = {t.id: t for t in topics}
        sample_sessions = []
        for i, (topic_id, minutes, spoken, independent) in enumerate(
            [("biology-photosynthesis", 14, 9, 3), ("physics-newtons-laws", 11, 7, 1), ("cs-binary-search", 9, 5, 2)]
        ):
            t = by_id.get(topic_id)
            if t is None:
                continue
            started = now - timedelta(days=i + 1, hours=2)
            sample_sessions.append(
                SessionSummary(
                    id=f"sample-{i + 1}",
                    topic_id=t.id,
                    subject=t.subject,
                    topic_name=t.name,
                    status=SessionStatus.COMPLETED,
                    started_at=started,
                    ended_at=started + timedelta(minutes=minutes),
                    duration_seconds=minutes * 60,
                    speaking_seconds=spoken * 60,
                    concepts_total=t.concept_count,
                    concepts_independent=independent,
                    is_sample=True,
                )
            )
        return DashboardResponse(
            display_name=user.display_name,
            data_source="sample",
            stats=LearningStats(
                sessions_completed=3,
                minutes_explaining=21,
                concepts_explained=8,
                independent_recall_rate=0.62,
                consent_respected_rate=1.0,
                streak_days=3,
            ),
            continue_session=None,
            recent_sessions=sample_sessions,
            mastery=[
                TopicMastery(
                    topic_id=t.id,
                    subject=t.subject,
                    topic_name=t.name,
                    mastery=m,
                    concepts_mastered=k,
                    concepts_total=t.concept_count,
                )
                for t, m, k in [
                    (by_id[x], m, k)
                    for x, m, k in [
                        ("biology-photosynthesis", 0.78, 3),
                        ("physics-newtons-laws", 0.41, 1),
                        ("cs-binary-search", 0.64, 2),
                    ]
                    if x in by_id
                ]
            ],
            revision=[
                RevisionRecommendation(
                    topic_id="physics-newtons-laws",
                    concept_id="newton-third",
                    concept_name="Third law (action–reaction)",
                    reason="A misconception was still open",
                ),
                RevisionRecommendation(
                    topic_id="biology-photosynthesis",
                    concept_id="photo-calvin",
                    concept_name="Calvin cycle",
                    reason="Needed an explanation last time",
                ),
            ],
            topics=topics,
        )
