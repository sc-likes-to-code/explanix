"""Session Orchestrator.

Coordinates the engines for each learning session. It owns *sequencing* and
*side effects* (persistence, broadcasting, content generation); each engine
owns its own decision logic and is testable alone:

    transcript ─▶ ListeningEngine ─▶ InterventionService (CAIE) ─▶ Effects
                       │                                            │
                       └─▶ EvaluationEngine ─▶ MisconceptionTracker │
                                                                    ▼
                                       ScaffoldingEngine (only if CAIE authorised)

All mutation of a session happens under its runtime lock, so concurrent
REST calls, WebSocket messages and timer ticks are serialised.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from app.core.errors import InvalidStateError, NotFoundError
from app.core.logging import get_logger
from app.core.security import CurrentUser
from app.database.repository import Repository
from app.engines.evaluation.evaluation_engine import EvaluationEngine
from app.engines.intervention import ConsentController, Effects
from app.engines.intervention.consent_controller import ConsentInterpretation
from app.engines.scaffolding.scaffolding_engine import TEACH_BACK_PROMPT, ScaffoldingEngine
from app.models.records import (
    InterventionEventRecord,
    MessageRecord,
    MisconceptionRecord,
    RecallEpisodeRecord,
    SessionEventRecord,
    SessionRecord,
)
from app.orchestrator.event_bus import EventBus
from app.orchestrator.runtime import SessionRuntime
from app.schemas.enums import (
    SCAFFOLD_MESSAGE_KIND,
    TIMEOUT_AUTO_EXPLAIN,
    AssistanceLevel,
    ConsentDecision,
    ConsentSource,
    InterventionState,
    MessageRole,
    SessionStatus,
)
from app.schemas.events import (
    AssistantMessagePayload,
    MisconceptionDetectedPayload,
    SessionEvent,
    SessionEventType,
    TranscriptUpdatedPayload,
    make_event,
)
from app.schemas.learning import (
    ActionResult,
    ConceptProgress,
    ConsentResult,
    ConsentSubmission,
    ConversationMessage,
    ExplanationEvaluation,
    LearningSession,
    SpeechResult,
    SpeechSubmission,
)
from app.schemas.preferences import LearningTimingSettings
from app.services.topic_service import TopicService

logger = get_logger(__name__)

Clock = Callable[[], datetime]


def utcnow() -> datetime:
    return datetime.now(UTC)


def concept_done_message(done: list[str], next_name: str | None) -> str:
    """Short, fixed acknowledgement when concepts are completed (no AI call)."""
    covered = done[0] if len(done) == 1 else ", ".join(done[:-1]) + f" and {done[-1]}"
    if next_name:
        return f"Got it — that covers {covered}. Next, explain {next_name}."
    return f"Got it — that covers {covered}. That's every idea in this topic; end the session when you're ready for your report."


class SessionOrchestrator:
    def __init__(
        self,
        *,
        repo: Repository,
        topics: TopicService,
        evaluation: EvaluationEngine,
        scaffolding: ScaffoldingEngine,
        bus: EventBus,
        clock: Clock = utcnow,
    ) -> None:
        self.repo = repo
        self.topics = topics
        self.evaluation = evaluation
        self.scaffolding = scaffolding
        self.bus = bus
        self.clock = clock
        self.consent_controller = ConsentController()
        self._runtimes: dict[str, SessionRuntime] = {}

    # ---- runtime management ------------------------------------------------------

    async def _runtime(self, user: CurrentUser, session_id: str) -> SessionRuntime:
        runtime = self._runtimes.get(session_id)
        if runtime is not None:
            # Ownership check on every access; 404 avoids revealing other users' ids.
            if runtime.record.user_id != user.id:
                raise NotFoundError("Learning session not found")
            return runtime
        record = await self.repo.get_session(session_id, user.id)
        if record is None:
            raise NotFoundError("Learning session not found")
        concepts = await self.repo.list_session_concepts(session_id, user.id)
        runtime = SessionRuntime.create(record, self.topics.get(record.topic_id), concepts)
        for message in await self.repo.list_messages(session_id, user.id):
            runtime.context.add(message.role, message.text)
        self._runtimes[session_id] = runtime
        return runtime

    def active_session_ids(self) -> list[str]:
        return [sid for sid, rt in self._runtimes.items() if rt.record.status == SessionStatus.ACTIVE]

    def owner_of(self, session_id: str) -> str | None:
        runtime = self._runtimes.get(session_id)
        return runtime.record.user_id if runtime else None

    # ---- views ----------------------------------------------------------------------

    def _elapsed(self, record: SessionRecord, now: datetime) -> float:
        end = record.ended_at or now
        paused = record.paused_seconds
        if record.paused_at and not record.ended_at:
            paused += (now - record.paused_at).total_seconds()
        return max(0.0, round((end - record.started_at).total_seconds() - paused, 2))

    async def view(self, runtime: SessionRuntime, include_messages: bool = False) -> LearningSession:
        now = self.clock()
        record = runtime.record
        messages: list[ConversationMessage] = []
        if include_messages:
            messages = [
                ConversationMessage(id=m.id, role=m.role, text=m.text, kind=m.kind, created_at=m.created_at)
                for m in await self.repo.list_messages(record.id, record.user_id)
            ]
        return LearningSession(
            id=record.id,
            user_id=record.user_id,
            topic_id=record.topic_id,
            subject=runtime.topic.subject,
            topic_name=runtime.topic.name,
            status=record.status,
            state=runtime.intervention.state,
            settings=runtime.settings,
            current_concept_id=record.current_concept_id,
            concepts=[
                ConceptProgress(
                    concept_id=c.id,
                    name=c.name,
                    completeness=runtime.concepts[c.id].completeness,
                    correctness=runtime.concepts[c.id].correctness,
                    max_assistance_level=runtime.concepts[c.id].max_assistance_level,
                    has_open_misconception=bool(runtime.misconceptions.open_for_concept(c.id)),
                    is_current=c.id == record.current_concept_id,
                )
                for c in runtime.topic.concepts
            ],
            recall=runtime.intervention.recall_status(now),
            started_at=record.started_at,
            ended_at=record.ended_at,
            elapsed_seconds=self._elapsed(record, now),
            messages=messages,
        )

    # ---- commands -------------------------------------------------------------------

    async def create_session(self, user: CurrentUser, topic_id: str, settings: LearningTimingSettings) -> LearningSession:
        topic = self.topics.get(topic_id)
        record = SessionRecord(
            user_id=user.id,
            topic_id=topic.id,
            learning_pace=settings.learning_pace.value,
            thinking_interval_seconds=settings.thinking_interval_seconds,
            permission_request_limit=settings.permission_request_limit,
            timeout_behavior=settings.timeout_behavior.value,
            started_at=self.clock(),
        )
        runtime = SessionRuntime.create(record, topic)
        await self.repo.create_session(record)
        await self.repo.upsert_session_concepts(runtime.concept_records())
        self._runtimes[record.id] = runtime
        opening = (
            f"Let's learn {topic.name} by teaching. Explain it to me in your own words — "
            f"start with {topic.concepts[0].name.lower()}. Take as long as you need; I'll only offer help if you want it."
        )
        fx = Effects()
        await self._assistant_message(runtime, opening, "system", fx)
        await self._commit(runtime, fx)
        return await self.view(runtime, include_messages=True)

    async def get_session(self, user: CurrentUser, session_id: str) -> LearningSession:
        runtime = await self._runtime(user, session_id)
        async with runtime.lock:
            await self._tick_locked(runtime)
            return await self.view(runtime, include_messages=True)

    async def speech_activity(self, user: CurrentUser, session_id: str, started: bool) -> list[SessionEvent]:
        """Voice-activity start/end from the learner's microphone.

        Drives two things: the CAIE hold (speaking is not silent recall) and the
        learner's speaking-time total, which is what "minutes explaining" counts.
        """
        runtime = await self._runtime(user, session_id)
        async with runtime.lock:
            now = self.clock()
            if started:
                if runtime.record.status != SessionStatus.ACTIVE:
                    return []
                fx = runtime.intervention.speech_started(now)
                runtime.speaking.start(now)
                await self._commit(runtime, fx, persist=False)
                return fx.events
            fx = runtime.intervention.speech_ended(now)
            await self._close_speaking(runtime, now)
            await self._commit(runtime, fx, persist=False)
            return fx.events

    async def assistant_speech(self, user: CurrentUser, session_id: str, started: bool) -> None:
        """Explanix's voice output started or ended on the client (TTS).

        While Explanix speaks, the learner's thinking time is held. The learner
        cannot be speaking at the same time (the microphone is suspended), so
        any open speaking segment is closed first.
        """
        runtime = await self._runtime(user, session_id)
        async with runtime.lock:
            now = self.clock()
            if started:
                if runtime.record.status != SessionStatus.ACTIVE:
                    return
                await self._close_speaking(runtime, now)
                runtime.intervention.assistant_speech_started(now)
            else:
                runtime.intervention.assistant_speech_ended(now)

    async def client_disconnected(self, session_id: str) -> None:
        """A live connection closed: close open speech and release timer holds."""
        runtime = self._runtimes.get(session_id)
        if runtime is None:
            return
        async with runtime.lock:
            now = self.clock()
            await self._close_speaking(runtime, now)
            runtime.intervention.release_client_holds(now)

    async def _close_speaking(self, runtime: SessionRuntime, now: datetime) -> None:
        spoken = runtime.speaking.stop(now)
        if spoken:
            runtime.record.speaking_seconds = round(runtime.record.speaking_seconds + spoken, 2)
            runtime.record.updated_at = now
            await self.repo.update_session(runtime.record)

    async def submit_speech(self, user: CurrentUser, session_id: str, speech: SpeechSubmission) -> SpeechResult:
        runtime = await self._runtime(user, session_id)
        async with runtime.lock:
            self._require_active(runtime)
            now = self.clock()
            fx = Effects()
            text = " ".join(speech.text.split())

            # A spoken answer to an open permission request is consent input,
            # interpreted deterministically. Anything unclear is treated as the
            # learner continuing their explanation.
            if speech.is_final and runtime.intervention.state == InterventionState.REQUESTING_CONSENT:
                interpretation = self.consent_controller.resolve(decision=None, utterance=text, source=ConsentSource.VOICE)
                if interpretation.decision != ConsentDecision.UNCLEAR:
                    await self._record_student(runtime, text, fx, kind="consent_reply")
                    await self._handle_consent(runtime, interpretation, fx)
                    await self._commit(runtime, fx)
                    return SpeechResult(session=await self.view(runtime), events=fx.events)

            segment = runtime.listening.accept(text, speech.is_final, now, speech.confidence)
            if not speech.is_final:
                fx.events.append(
                    make_event(
                        runtime.record.id,
                        SessionEventType.TRANSCRIPT_UPDATED,
                        TranscriptUpdatedPayload(
                            message_id=segment.id,
                            text=text,
                            is_final=False,
                            full_transcript_chars=len(runtime.listening.buffer.full_text),
                        ),
                    )
                )
                await self._commit(runtime, fx, persist=False)
                return SpeechResult(session=await self.view(runtime), events=fx.events)

            if speech.language:
                runtime.context.language = speech.language
            was_teach_back = runtime.intervention.state == InterventionState.TEACH_BACK
            await self._record_student(runtime, text, fx, message_id=segment.id)
            fx.extend(runtime.intervention.transcript(text, now))
            evaluation = await self._evaluate(runtime, fx, teach_back_text=text if was_teach_back else None)
            await self._apply_effects(runtime, fx)
            await self._commit(runtime, fx)
            return SpeechResult(session=await self.view(runtime), events=fx.events, evaluation=evaluation)

    async def submit_consent(self, user: CurrentUser, session_id: str, submission: ConsentSubmission) -> ConsentResult:
        runtime = await self._runtime(user, session_id)
        async with runtime.lock:
            self._require_active(runtime)
            fx = Effects()
            interpretation = self.consent_controller.resolve(
                decision=submission.decision, utterance=submission.utterance, source=submission.source
            )
            if submission.utterance:
                await self._record_student(runtime, submission.utterance, fx, kind="consent_reply")
            await self._handle_consent(runtime, interpretation, fx)
            await self._commit(runtime, fx)
            return ConsentResult(
                session=await self.view(runtime),
                events=fx.events,
                interpreted=interpretation.decision,
                granted=any(e.type == SessionEventType.INTERVENTION_STARTED for e in fx.events),
            )

    async def pause(self, user: CurrentUser, session_id: str) -> ActionResult:
        runtime = await self._runtime(user, session_id)
        async with runtime.lock:
            if runtime.record.status == SessionStatus.COMPLETED:
                raise InvalidStateError("Session is already completed")
            await self._close_speaking(runtime, self.clock())
            fx = runtime.intervention.pause(self.clock())
            self._mark_paused(runtime)
            await self._commit(runtime, fx)
            return ActionResult(session=await self.view(runtime), events=fx.events)

    async def resume(self, user: CurrentUser, session_id: str) -> ActionResult:
        runtime = await self._runtime(user, session_id)
        async with runtime.lock:
            if runtime.record.status == SessionStatus.COMPLETED:
                raise InvalidStateError("Session is already completed")
            now = self.clock()
            fx = runtime.intervention.resume(now)
            record = runtime.record
            if record.paused_at:
                record.paused_seconds += (now - record.paused_at).total_seconds()
                record.paused_at = None
            record.status = SessionStatus.ACTIVE
            await self._commit(runtime, fx)
            return ActionResult(session=await self.view(runtime), events=fx.events)

    async def complete(self, user: CurrentUser, session_id: str) -> ActionResult:
        runtime = await self._runtime(user, session_id)
        async with runtime.lock:
            now = self.clock()
            await self._close_speaking(runtime, now)
            fx = runtime.intervention.complete(now)
            record = runtime.record
            if record.paused_at:
                record.paused_seconds += (now - record.paused_at).total_seconds()
                record.paused_at = None
            record.status = SessionStatus.COMPLETED
            record.ended_at = record.ended_at or now
            await self._commit(runtime, fx)
            return ActionResult(session=await self.view(runtime), events=fx.events)

    async def tick(self, session_id: str) -> list[SessionEvent]:
        """Advance timers for a live session (called by the WebSocket ticker)."""
        runtime = self._runtimes.get(session_id)
        if runtime is None:
            return []
        async with runtime.lock:
            return await self._tick_locked(runtime)

    async def runtime_for(self, user: CurrentUser, session_id: str) -> SessionRuntime:
        return await self._runtime(user, session_id)

    # ---- internals -------------------------------------------------------------------

    def _require_active(self, runtime: SessionRuntime) -> None:
        if runtime.record.status == SessionStatus.COMPLETED:
            raise InvalidStateError("Session is already completed")
        if runtime.record.status == SessionStatus.PAUSED:
            raise InvalidStateError("Session is paused; resume it first")

    def _mark_paused(self, runtime: SessionRuntime) -> None:
        if runtime.record.status != SessionStatus.PAUSED:
            runtime.record.status = SessionStatus.PAUSED
            runtime.record.paused_at = self.clock()

    async def _tick_locked(self, runtime: SessionRuntime) -> list[SessionEvent]:
        if runtime.record.status != SessionStatus.ACTIVE:
            return []
        fx = runtime.intervention.tick(self.clock())
        if not fx.events:
            return []
        await self._apply_effects(runtime, fx)
        await self._commit(runtime, fx)
        return fx.events

    async def _handle_consent(self, runtime: SessionRuntime, interpretation: ConsentInterpretation, fx: Effects) -> None:
        result = runtime.intervention.consent(interpretation, self.clock())
        fx.extend(result)
        # Only acknowledge a "no" that actually answered an open request; a duplicate
        # must not repeat (and re-speak) the message.
        declined = any(e.type == SessionEventType.CONSENT_DENIED for e in result.events)
        if declined and runtime.intervention.state == InterventionState.WAITING_AGAIN:
            await self._assistant_message(runtime, "Of course — take your time. I'll stay quiet.", "feedback", fx, speak=True)
        await self._apply_effects(runtime, fx)

    async def _record_student(
        self, runtime: SessionRuntime, text: str, fx: Effects, *, kind: str | None = None, message_id: str | None = None
    ) -> None:
        record = MessageRecord(
            session_id=runtime.record.id, user_id=runtime.record.user_id, role=MessageRole.STUDENT, text=text, kind=kind
        )
        if message_id:
            record.id = message_id
        runtime.context.add(MessageRole.STUDENT, text)
        await self.repo.add_message(record)
        fx.events.append(
            make_event(
                runtime.record.id,
                SessionEventType.TRANSCRIPT_UPDATED,
                TranscriptUpdatedPayload(
                    message_id=record.id, text=text, is_final=True, full_transcript_chars=len(runtime.listening.buffer.full_text)
                ),
            )
        )

    async def _assistant_message(self, runtime: SessionRuntime, text: str, kind: str, fx: Effects, speak: bool = True) -> None:
        record = MessageRecord(
            session_id=runtime.record.id, user_id=runtime.record.user_id, role=MessageRole.ASSISTANT, text=text, kind=kind
        )
        runtime.context.add(MessageRole.ASSISTANT, text)
        await self.repo.add_message(record)
        fx.events.append(
            make_event(
                runtime.record.id,
                SessionEventType.ASSISTANT_MESSAGE,
                AssistantMessagePayload(message_id=record.id, text=text, kind=kind, speak=speak),  # type: ignore[arg-type]
            )
        )

    async def _evaluate_teach_back(self, runtime: SessionRuntime, teach_back_text: str) -> dict[str, object] | None:
        concept_id = runtime.record.current_concept_id
        concept = next((c for c in runtime.topic.concepts if c.id == concept_id), None)
        if concept is None:
            return None
        state = runtime.concepts[concept.id]
        state.teach_back_attempts += 1
        reasoning = getattr(self.scaffolding, "reasoning", None)
        if reasoning is not None and reasoning.available:
            try:
                tb = await reasoning.evaluate_teach_back(concept, teach_back_text, language=runtime.context.language)
                state.teach_back_passed = bool(tb.understood and tb.genuine_understanding)
                return tb.model_dump(mode="json")
            except Exception as exc:
                logger.info("teach_back_fallback", extra={"reason": str(exc)})
        # Deterministic fallback: check coverage and absence of open misconceptions
        heuristic = self.evaluation.fallback.evaluate_text(runtime.topic, teach_back_text, teach_back_text)
        c_eval = next((c for c in heuristic.concepts if c.concept_id == concept.id), None)
        understood = bool(c_eval and c_eval.completeness >= 0.5 and not heuristic.misconceptions)
        state.teach_back_passed = understood
        return {
            "understood": understood,
            "genuine_understanding": understood,
            "correctness": c_eval.correctness if c_eval else 0.0,
            "completeness": c_eval.completeness if c_eval else 0.0,
            "needs_further_assistance": not understood,
            "feedback": (
                "Good teach-back — you captured the key idea in your own words."
                if understood
                else "You're getting closer; feel free to keep explaining or ask for another hint."
            ),
        }

    async def _evaluate(
        self, runtime: SessionRuntime, fx: Effects, *, teach_back_text: str | None = None
    ) -> ExplanationEvaluation:
        now = self.clock()
        evaluation = await self.evaluation.evaluate(runtime.topic, runtime.context, runtime.record.current_concept_id)
        teach_back_result = await self._evaluate_teach_back(runtime, teach_back_text) if teach_back_text else None
        definitions = {m.id: m for m in runtime.topic.misconceptions}
        present = {m.misconception_id for m in evaluation.misconceptions}
        complete_before = {cid for cid, s in runtime.concepts.items() if s.complete}

        for found in evaluation.misconceptions:
            definition = definitions[found.misconception_id]
            if runtime.misconceptions.record(definition, found.evidence, now):
                fx.events.append(
                    make_event(
                        runtime.record.id,
                        SessionEventType.MISCONCEPTION_DETECTED,
                        MisconceptionDetectedPayload(
                            misconception_id=definition.id,
                            concept_id=definition.concept_id,
                            statement=definition.statement,
                            correction=definition.correction,
                            evidence=found.evidence,
                        ),
                    )
                )
                await self.repo.upsert_misconception(
                    MisconceptionRecord(
                        session_id=runtime.record.id,
                        user_id=runtime.record.user_id,
                        concept_id=definition.concept_id,
                        misconception_key=definition.id,
                        evidence=found.evidence,
                        detected_at=now,
                    )
                )

        for item in evaluation.concepts:
            state = runtime.concepts.get(item.concept_id)
            if state is None:
                continue
            state.addressed = True
            state.covered_point_ids |= set(item.covered_point_ids)
            concept = next(c for c in runtime.topic.concepts if c.id == item.concept_id)
            state.completeness = round(len(state.covered_point_ids) / len(concept.expected_points), 2)
            state.correctness = item.correctness
            if item.correctness >= 0.7:
                resolved = runtime.misconceptions.resolve_for_concept(
                    item.concept_id, present, assisted=state.max_assistance_level is not None, now=now
                )
                for r in resolved:
                    await self.repo.upsert_misconception(
                        MisconceptionRecord(
                            session_id=runtime.record.id,
                            user_id=runtime.record.user_id,
                            concept_id=r.definition.concept_id,
                            misconception_key=r.definition.id,
                            evidence=r.evidence,
                            detected_at=r.detected_at,
                            resolved_at=r.resolved_at,
                            resolved_with_assistance=r.resolved_with_assistance,
                        )
                    )

        # Never move on while the learner is mid-recall on the current concept: the
        # episode (and any help they ask for) belongs to it. Advance on the next turn.
        episode = runtime.intervention.episode
        if episode is None or episode.resolution is not None:
            previous = runtime.record.current_concept_id
            current = runtime.refresh_current_concept()
            if current != previous:
                fx.events.append(
                    make_event(runtime.record.id, SessionEventType.CONCEPT_ADVANCED, {"previous": previous, "current": current})
                )
                done = [
                    c.name
                    for c in runtime.topic.concepts
                    if runtime.concepts[c.id].complete and (c.id == previous or c.id not in complete_before)
                ]
                if done:
                    next_name = next((c.name for c in runtime.topic.concepts if c.id == current), None)
                    await self._assistant_message(runtime, concept_done_message(done, next_name), "feedback", fx)
        eval_payload = evaluation.model_dump(mode="json")
        if teach_back_result is not None:
            eval_payload["teach_back"] = teach_back_result
        fx.events.append(make_event(runtime.record.id, SessionEventType.EVALUATION_UPDATED, eval_payload))
        return evaluation

    async def _apply_effects(self, runtime: SessionRuntime, fx: Effects) -> None:
        """Turn CAIE effects into messages, content and persisted intervention records."""
        record = runtime.record
        for event in list(fx.events):
            kind = {
                SessionEventType.CONSENT_REQUESTED: "consent_requested",
                SessionEventType.CONSENT_GRANTED: "consent_granted",
                SessionEventType.CONSENT_DENIED: "consent_denied",
                SessionEventType.RECALL_TIMEOUT: "timeout",
            }.get(event.type)
            if kind is None:
                continue
            p = event.payload
            await self.repo.add_intervention_event(
                InterventionEventRecord(
                    session_id=record.id,
                    user_id=record.user_id,
                    episode_id=p.get("episode_id"),
                    kind=kind,
                    decision=p.get("decision"),
                    source=p.get("source"),
                    attempt=p.get("attempt"),
                    message=p.get("prompt"),
                    occurred_at=event.occurred_at,
                )
            )
            if event.type == SessionEventType.CONSENT_REQUESTED:
                await self._assistant_message(runtime, p["prompt"], "consent_request", fx)

        command = fx.assistance
        if command is not None and runtime.intervention.state == InterventionState.ASSISTING:
            fx.assistance = None
            concept = next(
                (c for c in runtime.topic.concepts if c.id == command.concept_id),
                runtime.topic.concepts[0],
            )
            state = runtime.concepts[concept.id]
            missing = next((p.text for p in concept.expected_points if p.id not in state.covered_point_ids), None)
            scaffold = await self.scaffolding.generate(
                concept, command.level, missing, runtime.context, attempt=len(runtime.intervention.episodes)
            )
            if state.max_assistance_level is None or command.level.value > state.max_assistance_level.value:
                state.max_assistance_level = command.level
            text = scaffold.message
            if command.level.value >= AssistanceLevel.PARTIAL_EXPLANATION.value:
                text = f"{text} {TEACH_BACK_PROMPT}"
            await self.repo.add_intervention_event(
                InterventionEventRecord(
                    session_id=record.id,
                    user_id=record.user_id,
                    episode_id=command.episode_id,
                    kind="assistance",
                    decision=TIMEOUT_AUTO_EXPLAIN if command.automatic else command.trigger.value,
                    assistance_level=command.level.value,
                    message=text,
                )
            )
            await self._assistant_message(runtime, text, SCAFFOLD_MESSAGE_KIND[command.level], fx)
            fx.extend(runtime.intervention.assistance_delivered(command.level, text, self.clock()))

        if fx.skip_concept:
            fx.skip_concept = False
            skipped = record.current_concept_id
            if skipped:
                runtime.concepts[skipped].skipped = True
                current = runtime.refresh_current_concept()
                fx.events.append(
                    make_event(
                        record.id, SessionEventType.CONCEPT_ADVANCED, {"previous": skipped, "current": current, "skipped": True}
                    )
                )
                await self._assistant_message(
                    runtime, "Let's park that one for revision later and keep going with the next idea.", "system", fx
                )

    async def _commit(self, runtime: SessionRuntime, fx: Effects, persist: bool = True) -> None:
        record = runtime.record
        record.state = runtime.intervention.state
        record.updated_at = self.clock()
        if persist:
            await self.repo.update_session(record)
            await self.repo.upsert_session_concepts(runtime.concept_records())
            for episode in runtime.intervention.episodes[-3:]:
                await self.repo.upsert_recall_episode(
                    RecallEpisodeRecord(
                        id=episode.id,
                        session_id=record.id,
                        user_id=record.user_id,
                        concept_id=episode.concept_id,
                        signal=episode.signal.kind.value,
                        started_at=episode.timer.started_at,
                        attempts_made=episode.attempts_made,
                        max_assistance_level=episode.highest_level.value if episode.highest_level else None,
                        resolution=episode.resolution,
                        resolved_at=episode.resolved_at,
                        thinking_interval_seconds=episode.timer.thinking_interval_seconds,
                        permission_request_limit=episode.timer.permission_request_limit,
                    )
                )
            persistable = [
                e
                for e in fx.events
                if e.type not in (SessionEventType.STUDENT_SPEECH_STARTED, SessionEventType.STUDENT_SPEECH_ENDED)
            ]
            if persistable:
                await self.repo.append_events(
                    [
                        SessionEventRecord(
                            id=e.id,
                            session_id=record.id,
                            user_id=record.user_id,
                            type=e.type.value,
                            payload=e.payload,
                            occurred_at=e.occurred_at,
                        )
                        for e in persistable
                    ]
                )
        await self.bus.publish(fx.events)
