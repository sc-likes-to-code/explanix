"""Consent-Based Adaptive Intervention Engine (CAIE) — per-session service.

Owns the CAIE state for one learning session. It is pure with respect to
time (``now`` is always passed in) and I/O (it returns events and commands;
the orchestrator persists, broadcasts and generates content).

Invariants (enforced here and covered by tests):

* Assistance is only started after a granting consent decision, or after an
  unprompted explicit help/answer request from the learner.
* Silence never grants consent. Unanswered requests resolve to "keep waiting".
* At most ``permission_request_limit`` consent requests per recall episode.
* Consent requests happen at T_interval × k; the timeout at T_max.
* Thinking time only runs while the learner is silent *and* Explanix is not
  speaking. While either is speaking the timer is held: no time accrues, no
  request or timeout fires, and the remaining time is preserved (not reset)
  when the hold ends. A hold left open by a lost client is released after
  ``HOLD_CAP_SECONDS`` so timers can never freeze forever.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from enum import Enum
from uuid import uuid4

from app.engines.intervention.consent_controller import ConsentInterpretation
from app.engines.intervention.intervention_policy import InterventionPolicy, PolicyAction
from app.engines.intervention.intervention_state import is_in_recall_episode, transition
from app.engines.intervention.recall_detector import RecallDetector, RecallSignal
from app.engines.intervention.recall_timer import RecallTimer
from app.schemas.enums import (
    AssistanceLevel,
    ConsentDecision,
    ConsentSource,
    InterventionState,
    RecallSignalKind,
)
from app.schemas.events import (
    ConsentRequestedPayload,
    ConsentResolvedPayload,
    InterventionPayload,
    RecallDetectedPayload,
    RecallTimeoutPayload,
    SessionEvent,
    SessionEventType,
    StateChangedPayload,
    make_event,
)
from app.schemas.learning import PendingConsent, RecallStatus
from app.schemas.preferences import LearningTimingSettings, TimeoutBehavior

S = InterventionState

HOLD_CAP_SECONDS = 120.0


class Hold(str, Enum):
    """Why thinking time is currently not running."""

    ASSISTANT_SPEAKING = "assistant_speaking"
    LEARNER_SPEAKING = "learner_speaking"


CONSENT_PROMPTS = (
    "Take your time. Would you like a small hint, or would you rather keep thinking?",
    "You're still working on it — that's fine. Want a nudge, or keep going on your own?",
    "Last check from me: would a hint help, or shall I stay quiet?",
)


@dataclass(slots=True)
class RecallEpisode:
    id: str
    concept_id: str | None
    signal: RecallSignal
    timer: RecallTimer
    attempts_made: int = 0
    decisions: list[ConsentDecision] = field(default_factory=list)
    assistance_levels: list[AssistanceLevel] = field(default_factory=list)
    timeout_applied: bool = False
    # The consent request currently awaiting an answer (restored into snapshots,
    # so a refreshed or reconnected client can still show it).
    open_request_prompt: str | None = None
    open_request_elapsed: float | None = None
    resolution: str | None = None  # self_recovered | assisted | skipped | paused | completed
    resolved_at: datetime | None = None

    @property
    def highest_level(self) -> AssistanceLevel | None:
        return max(self.assistance_levels, key=lambda lvl: lvl.value) if self.assistance_levels else None


@dataclass(frozen=True, slots=True)
class AssistanceCommand:
    """Instructs the orchestrator to generate and deliver scaffolding."""

    episode_id: str
    concept_id: str | None
    level: AssistanceLevel
    trigger: ConsentDecision
    # True when help comes from the learner's timeout setting (auto-explain),
    # not from anything the learner said or tapped.
    automatic: bool = False


@dataclass(slots=True)
class Effects:
    events: list[SessionEvent] = field(default_factory=list)
    assistance: AssistanceCommand | None = None
    skip_concept: bool = False

    def extend(self, other: Effects) -> Effects:
        self.events.extend(other.events)
        self.assistance = other.assistance or self.assistance
        self.skip_concept = self.skip_concept or other.skip_concept
        return self


class InterventionService:
    def __init__(
        self,
        session_id: str,
        settings: LearningTimingSettings,
        *,
        detector: RecallDetector | None = None,
        policy: InterventionPolicy | None = None,
        initial_state: InterventionState = S.LISTENING,
    ) -> None:
        self.session_id = session_id
        self.settings = settings
        self.detector = detector or RecallDetector()
        self.policy = policy or InterventionPolicy()
        self.state = initial_state
        self.current_concept_id: str | None = None
        self.episode: RecallEpisode | None = None
        self.episodes: list[RecallEpisode] = []
        self.speaking = False
        self.last_speech_ended_at: datetime | None = None
        self.holds: set[Hold] = set()
        self.hold_started_at: datetime | None = None

    # ---- timer holds -----------------------------------------------------------

    @property
    def held(self) -> bool:
        return bool(self.holds)

    def _hold(self, reason: Hold, now: datetime) -> None:
        if not self.holds:
            self.hold_started_at = now
        self.holds.add(reason)

    def _release(self, reason: Hold, now: datetime) -> None:
        if reason not in self.holds:
            return
        self.holds.discard(reason)
        if not self.holds:
            self._end_hold(now)

    def _release_all(self, now: datetime) -> None:
        if self.holds:
            self.holds.clear()
            self._end_hold(now)

    def _end_hold(self, now: datetime) -> None:
        """Credit the held span back so it never counts as thinking or silence."""
        start = self.hold_started_at
        self.hold_started_at = None
        if start is None:
            return
        episode = self.episode
        if episode is not None:
            credited = (now - max(start, episode.timer.started_at)).total_seconds()
            if credited > 0:
                episode.timer = replace(episode.timer, paused_seconds=episode.timer.paused_seconds + credited)
        if self.last_speech_ended_at is not None:
            shift = now - max(start, self.last_speech_ended_at)
            if shift > timedelta(0):
                self.last_speech_ended_at += shift

    def _effective_now(self, now: datetime) -> datetime:
        """While held, time stands still for every CAIE timing rule."""
        return self.hold_started_at if self.holds and self.hold_started_at else now

    def _expire_stale_hold(self, now: datetime) -> None:
        start = self.hold_started_at
        if self.holds and start is not None and (now - start).total_seconds() > HOLD_CAP_SECONDS:
            # Release as of the cap: at most HOLD_CAP_SECONDS are credited.
            self.speaking = False
            self._release_all(start + timedelta(seconds=HOLD_CAP_SECONDS))

    # ---- helpers -------------------------------------------------------------

    def _event(self, event_type: SessionEventType, payload=None) -> SessionEvent:
        return make_event(self.session_id, event_type, payload)

    def _move(self, target: InterventionState, reason: str, fx: Effects) -> None:
        if target == self.state:
            return
        t = transition(self.state, target, reason)
        self.state = t.current
        fx.events.append(
            self._event(
                SessionEventType.STATE_CHANGED,
                StateChangedPayload(previous=t.previous, current=t.current, reason=reason),
            )
        )

    def _open_episode(self, signal: RecallSignal, started_at: datetime, fx: Effects) -> RecallEpisode:
        if self.episode is not None:
            self._close_episode("assisted" if self.episode.assistance_levels else "superseded", started_at)
        episode = RecallEpisode(
            id=str(uuid4()),
            concept_id=self.current_concept_id,
            signal=signal,
            timer=RecallTimer(
                started_at=started_at,
                thinking_interval_seconds=self.settings.thinking_interval_seconds,
                permission_request_limit=self.settings.permission_request_limit,
            ),
        )
        self.episode = episode
        self.episodes.append(episode)
        fx.events.append(
            self._event(
                SessionEventType.RECALL_DETECTED,
                RecallDetectedPayload(
                    episode_id=episode.id,
                    concept_id=episode.concept_id,
                    signal=signal.kind,
                    confidence=signal.confidence,
                ),
            )
        )
        return episode

    def _close_episode(self, resolution: str, now: datetime) -> None:
        if self.episode and self.episode.resolution is None:
            self.episode.resolution = resolution
            self.episode.resolved_at = now
        self.episode = None

    def _grant(
        self,
        decision: ConsentDecision,
        now: datetime,
        fx: Effects,
        signal: RecallSignal | None = None,
        *,
        automatic: bool = False,
    ) -> None:
        episode = self.episode
        if episode is None:
            # Unprompted help request: open an episode so the assistance is recorded.
            episode = self._open_episode(signal or RecallSignal(RecallSignalKind.HELP_REQUEST, 1.0, decision.value), now, fx)
        decision_result = self.policy.on_consent(decision=decision, previous_level=episode.highest_level)
        assert decision_result.level is not None
        episode.assistance_levels.append(decision_result.level)
        self._move(S.ASSISTING, decision_result.reason, fx)
        fx.events.append(
            self._event(
                SessionEventType.INTERVENTION_STARTED,
                InterventionPayload(episode_id=episode.id, concept_id=episode.concept_id, level=decision_result.level),
            )
        )
        fx.assistance = AssistanceCommand(
            episode_id=episode.id,
            concept_id=episode.concept_id,
            level=decision_result.level,
            trigger=decision,
            automatic=automatic,
        )

    # ---- inputs ------------------------------------------------------------------

    def speech_started(self, now: datetime) -> Effects:
        fx = Effects()
        if self.state in (S.PAUSED, S.COMPLETED) or self.speaking:
            return fx  # duplicate starts are ignored
        self.speaking = True
        # Speaking is not silent recall: hold the thinking-time clock.
        self._hold(Hold.LEARNER_SPEAKING, now)
        fx.events.append(self._event(SessionEventType.STUDENT_SPEECH_STARTED, {"at": now.isoformat()}))
        return fx

    def speech_ended(self, now: datetime) -> Effects:
        fx = Effects()
        if self.state in (S.PAUSED, S.COMPLETED):
            return fx
        was_speaking = self.speaking
        self.speaking = False
        self._release(Hold.LEARNER_SPEAKING, now)
        # The silence window starts now either way; only a real start→end pair
        # emits an event, so duplicated end signals are not re-broadcast.
        self.last_speech_ended_at = now
        if was_speaking:
            fx.events.append(self._event(SessionEventType.STUDENT_SPEECH_ENDED, {"at": now.isoformat()}))
        return fx

    def assistant_speech_started(self, now: datetime) -> None:
        """Explanix began speaking: the learner must not lose thinking time to it."""
        if self.state in (S.PAUSED, S.COMPLETED):
            return
        self._hold(Hold.ASSISTANT_SPEAKING, now)

    def assistant_speech_ended(self, now: datetime) -> None:
        """Explanix finished (or was interrupted): the remaining time resumes."""
        self._release(Hold.ASSISTANT_SPEAKING, now)

    def release_client_holds(self, now: datetime) -> None:
        """The client that reported speech went away; never leave timers frozen."""
        self.speaking = False
        self._release_all(now)

    def transcript(self, text: str, now: datetime) -> Effects:
        """A final transcript segment of the learner's explanation."""
        fx = Effects()
        if self.state in (S.PAUSED, S.COMPLETED):
            return fx
        self.last_speech_ended_at = now
        signal = self.detector.analyze_transcript(text)

        if signal and signal.is_request:
            decision = (
                ConsentDecision.EXPLICIT_ANSWER_REQUEST
                if signal.kind == RecallSignalKind.ANSWER_REQUEST
                else ConsentDecision.HELP_ME
            )
            if self.state == S.ASSISTING:
                return fx
            self._grant(decision, now, fx, signal)
            return fx

        if signal and self.state in (S.LISTENING, S.TEACH_BACK):
            self._open_episode(signal, now, fx)
            self._move(S.THINKING, f"recall difficulty ({signal.kind.value})", fx)
            return fx

        if is_in_recall_episode(self.state) and not signal:
            # The learner recovered on their own: the best outcome.
            self._close_episode("self_recovered", now)
            self._move(S.LISTENING, "learner resumed explaining", fx)
        elif self.state == S.TEACH_BACK:
            self._close_episode("assisted", now)
            self._move(S.LISTENING, "learner taught the concept back", fx)
        elif self.state == S.ASSISTING:
            # Learner spoke over the assistance; treat as resuming.
            self._close_episode("assisted", now)
            self._move(S.LISTENING, "learner resumed during assistance", fx)
        return fx

    def tick(self, now: datetime) -> Effects:
        """Advance time-based rules. Safe to call as often as desired."""
        fx = Effects()
        self._expire_stale_hold(now)
        if self.held:
            return fx  # time stands still while someone is speaking
        if self.state in (S.LISTENING, S.TEACH_BACK) and not self.speaking and self.last_speech_ended_at is not None:
            silent_for = (now - self.last_speech_ended_at).total_seconds()
            if silent_for > 0:
                signal = self.detector.analyze_silence(silent_for)
                if signal:
                    self._open_episode(signal, self.last_speech_ended_at, fx)
                    self._move(S.THINKING, "learner paused", fx)

        episode = self.episode
        if episode is None or not is_in_recall_episode(self.state):
            return fx

        decision = self.policy.on_tick(
            state=self.state,
            timer=episode.timer,
            attempts_made=episode.attempts_made,
            timeout_applied=episode.timeout_applied,
            now=now,
        )
        if decision.action == PolicyAction.REQUEST_CONSENT:
            if self.state == S.REQUESTING_CONSENT:
                # The previous request went unanswered: that is NOT consent.
                episode.decisions.append(ConsentDecision.UNANSWERED)
                fx.events.append(self._consent_resolved_event(episode, ConsentDecision.UNANSWERED, None, None))
                self._move(S.WAITING_AGAIN, "request unanswered", fx)
            episode.attempts_made += 1
            self._move(S.REQUESTING_CONSENT, decision.reason, fx)
            prompt = CONSENT_PROMPTS[min(episode.attempts_made - 1, len(CONSENT_PROMPTS) - 1)]
            episode.open_request_prompt = prompt
            episode.open_request_elapsed = round(episode.timer.elapsed(now), 2)
            fx.events.append(
                self._event(
                    SessionEventType.CONSENT_REQUESTED,
                    ConsentRequestedPayload(
                        episode_id=episode.id,
                        attempt=episode.attempts_made,
                        attempt_limit=self.settings.permission_request_limit,
                        elapsed_seconds=episode.open_request_elapsed,
                        max_wait_seconds=episode.timer.max_wait_seconds,
                        remaining_seconds=round(episode.timer.remaining(now), 2),
                        prompt=prompt,
                    ),
                )
            )
        elif decision.action == PolicyAction.APPLY_TIMEOUT:
            fx.extend(self._apply_timeout(episode, now))
        return fx

    def _apply_timeout(self, episode: RecallEpisode, now: datetime) -> Effects:
        fx = Effects()
        episode.timeout_applied = True
        if self.state == S.REQUESTING_CONSENT:
            episode.decisions.append(ConsentDecision.UNANSWERED)
            fx.events.append(self._consent_resolved_event(episode, ConsentDecision.UNANSWERED, None, None))
            self._move(S.WAITING_AGAIN, "final request unanswered", fx)
        behavior = self.settings.timeout_behavior
        fx.events.append(
            self._event(
                SessionEventType.RECALL_TIMEOUT,
                RecallTimeoutPayload(
                    episode_id=episode.id, behavior=behavior.value, elapsed_seconds=round(episode.timer.elapsed(now), 2)
                ),
            )
        )
        if behavior == TimeoutBehavior.SKIP_CONCEPT:
            self._close_episode("skipped", now)
            self._move(S.LISTENING, "timeout: concept skipped for revision", fx)
            fx.skip_concept = True
        elif behavior == TimeoutBehavior.AUTO_EXPLAIN:
            # The policy treats it like an answer request (full explanation), but
            # it is recorded as automatic: the learner did not ask for it.
            self._grant(ConsentDecision.EXPLICIT_ANSWER_REQUEST, now, fx, automatic=True)
        # CONTINUE_WAITING: remain in WAITING_AGAIN, silently, with no further requests.
        return fx

    def _consent_resolved_event(
        self,
        episode: RecallEpisode,
        decision: ConsentDecision,
        source: ConsentSource | None,
        utterance: str | None,
    ) -> SessionEvent:
        event_type = SessionEventType.CONSENT_GRANTED if decision.grants_assistance else SessionEventType.CONSENT_DENIED
        return self._event(
            event_type,
            ConsentResolvedPayload(
                episode_id=episode.id,
                decision=decision,
                source=source.value if source else "timer",
                utterance=utterance,
            ),
        )

    def consent(self, interpretation: ConsentInterpretation, now: datetime) -> Effects:
        fx = Effects()
        episode = self.episode
        # "Yes" answers an open permission request and nothing else: a duplicated or
        # late "yes" (double click, retry, second tab) must not grant more help.
        # Explicit requests ("help me", "tell me the answer") are honoured in any
        # active state, even with no request open: the learner may ask at any time.
        answers_open_request = self.state == S.REQUESTING_CONSENT
        explicit_request = interpretation.decision in (ConsentDecision.HELP_ME, ConsentDecision.EXPLICIT_ANSWER_REQUEST)
        if interpretation.granted and (
            answers_open_request or (explicit_request and self.state in (S.THINKING, S.WAITING_AGAIN, S.TEACH_BACK, S.LISTENING))
        ):
            if episode is not None:
                episode.decisions.append(interpretation.decision)
                fx.events.append(
                    self._consent_resolved_event(
                        episode, interpretation.decision, interpretation.source, interpretation.utterance
                    )
                )
            self._grant(interpretation.decision, now, fx)
            return fx

        if self.state != S.REQUESTING_CONSENT or episode is None:
            return fx  # A "no" with no open question changes nothing.

        episode.decisions.append(interpretation.decision)
        fx.events.append(
            self._consent_resolved_event(episode, interpretation.decision, interpretation.source, interpretation.utterance)
        )
        self._move(S.WAITING_AGAIN, f"learner chose to keep thinking ({interpretation.decision.value})", fx)
        return fx

    def assistance_delivered(self, level: AssistanceLevel, message: str, now: datetime) -> Effects:
        fx = Effects()
        if self.state != S.ASSISTING:
            return fx
        episode = self.episodes[-1] if self.episodes else None
        fx.events.append(
            self._event(
                SessionEventType.INTERVENTION_COMPLETED,
                InterventionPayload(
                    episode_id=episode.id if episode else "",
                    concept_id=episode.concept_id if episode else None,
                    level=level,
                    message=message,
                ),
            )
        )
        self._move(S.TEACH_BACK, "assistance delivered; inviting teach-back", fx)
        # The teach-back phase starts a fresh silence window.
        self.last_speech_ended_at = now
        return fx

    def pause(self, now: datetime, reason: str = "learner paused") -> Effects:
        fx = Effects()
        if self.state in (S.PAUSED, S.COMPLETED):
            return fx
        self._close_episode("paused", now)
        self._move(S.PAUSED, reason, fx)
        self.speaking = False
        self.holds.clear()
        self.hold_started_at = None
        fx.events.append(self._event(SessionEventType.SESSION_PAUSED, {"reason": reason}))
        return fx

    def resume(self, now: datetime) -> Effects:
        fx = Effects()
        if self.state != S.PAUSED:
            return fx
        self._move(S.LISTENING, "learner resumed", fx)
        self.last_speech_ended_at = None  # no silence counted until they speak again
        fx.events.append(self._event(SessionEventType.SESSION_RESUMED, {}))
        return fx

    def complete(self, now: datetime) -> Effects:
        fx = Effects()
        if self.state == S.COMPLETED:
            return fx
        self._close_episode("completed", now)
        self._move(S.COMPLETED, "session ended", fx)
        self.speaking = False
        self.holds.clear()
        self.hold_started_at = None
        fx.events.append(self._event(SessionEventType.SESSION_COMPLETED, {}))
        return fx

    def set_concept(self, concept_id: str | None) -> None:
        self.current_concept_id = concept_id

    # ---- views --------------------------------------------------------------------

    def recall_status(self, now: datetime) -> RecallStatus | None:
        episode = self.episode
        if episode is None:
            return None
        timer = episode.timer
        now = self._effective_now(now)
        return RecallStatus(
            episode_id=episode.id,
            concept_id=episode.concept_id,
            started_at=timer.started_at,
            elapsed_seconds=round(timer.elapsed(now), 2),
            attempts_made=episode.attempts_made,
            attempt_limit=timer.permission_request_limit,
            thinking_interval_seconds=timer.thinking_interval_seconds,
            max_wait_seconds=timer.max_wait_seconds,
            next_request_in_seconds=(None if episode.timeout_applied else timer.next_request_in(now, episode.attempts_made)),
            remaining_seconds=round(timer.remaining(now), 2),
            timed_out=episode.timeout_applied,
            timer_held=self.held,
            pending_consent=(
                PendingConsent(
                    attempt=episode.attempts_made,
                    attempt_limit=timer.permission_request_limit,
                    prompt=episode.open_request_prompt,
                    elapsed_at_request=episode.open_request_elapsed or 0.0,
                )
                if self.state == S.REQUESTING_CONSENT and episode.open_request_prompt
                else None
            ),
        )
