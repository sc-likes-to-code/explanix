"""Thinking-time holds (Explanix / learner speaking) and speaking-time accounting."""

from datetime import timedelta

from app.engines.intervention.intervention_service import HOLD_CAP_SECONDS, InterventionService
from app.engines.intervention.recall_detector import RecallDetector
from app.engines.listening.speaking_clock import MAX_SEGMENT_SECONDS, SpeakingClock
from app.schemas.enums import InterventionState as S
from app.schemas.events import SessionEventType as E
from tests.conftest import timing


def types(fx):
    return [e.type for e in fx.events]


def thinking(clock, interval=15, limit=2) -> InterventionService:
    """Return a service in THINKING whose episode has 5 s elapsed (it starts when silence began)."""
    svc = InterventionService("s1", timing(pace="custom", interval=interval, limit=limit))
    svc.speech_started(clock())
    svc.speech_ended(clock())
    clock.advance(5)
    svc.tick(clock())
    assert svc.state == S.THINKING
    return svc


def elapsed(svc, clock) -> float:
    return svc.recall_status(clock()).elapsed_seconds


# ---- Explanix speaking holds thinking time -------------------------------------------


def test_assistant_speech_freezes_recall_timer_and_preserves_remaining(clock):
    svc = thinking(clock)
    clock.advance(5)
    before = elapsed(svc, clock)
    svc.assistant_speech_started(clock())
    for _ in range(30):  # 30 s of Explanix speaking, ticked every second
        clock.advance(1)
        assert svc.tick(clock()).events == []
    status = svc.recall_status(clock())
    assert status.timer_held is True
    assert status.elapsed_seconds == before  # no thinking time lost
    svc.assistant_speech_ended(clock())
    assert elapsed(svc, clock) == before  # resumes from where it was, not reset
    clock.advance(3)
    assert elapsed(svc, clock) == before + 3


def test_no_consent_request_while_explanix_is_speaking(clock):
    svc = thinking(clock, interval=15)
    clock.advance(9)  # 14 s into the episode: 1 s before the first checkpoint
    svc.assistant_speech_started(clock())
    clock.advance(20)
    assert E.CONSENT_REQUESTED not in types(svc.tick(clock()))
    svc.assistant_speech_ended(clock())
    clock.advance(0.5)
    assert E.CONSENT_REQUESTED not in types(svc.tick(clock()))
    clock.advance(1)
    assert E.CONSENT_REQUESTED in types(svc.tick(clock()))


def test_consent_prompt_speech_does_not_consume_next_interval(clock):
    svc = thinking(clock, interval=15, limit=2)
    clock.advance(10)
    assert E.CONSENT_REQUESTED in types(svc.tick(clock()))  # first request at 15 s
    svc.assistant_speech_started(clock())  # the prompt is read aloud
    clock.advance(6)
    svc.tick(clock())
    svc.assistant_speech_ended(clock())
    clock.advance(14)
    assert E.CONSENT_REQUESTED not in types(svc.tick(clock()))  # 29 s of thinking
    clock.advance(1)
    assert E.CONSENT_REQUESTED in types(svc.tick(clock()))  # 30 s of thinking


def test_assistant_speech_does_not_count_as_learner_silence(clock):
    svc = InterventionService("s1", timing(), detector=RecallDetector(silence_threshold_seconds=4.0))
    svc.speech_started(clock())
    svc.speech_ended(clock())
    clock.advance(2)
    svc.assistant_speech_started(clock())
    clock.advance(10)
    assert svc.tick(clock()).events == []
    svc.assistant_speech_ended(clock())
    clock.advance(1)  # 3 s of real silence: still below the 4 s threshold
    svc.tick(clock())
    assert svc.state == S.LISTENING
    clock.advance(1.5)
    svc.tick(clock())
    assert svc.state == S.THINKING


def test_interrupted_or_duplicate_assistant_speech_signals_are_safe(clock):
    svc = thinking(clock)
    clock.advance(3)
    before = elapsed(svc, clock)
    svc.assistant_speech_started(clock())
    svc.assistant_speech_started(clock())  # duplicate start
    clock.advance(5)
    svc.assistant_speech_ended(clock())
    svc.assistant_speech_ended(clock())  # duplicate end (e.g. cancel + onend)
    assert elapsed(svc, clock) == before
    clock.advance(2)
    assert elapsed(svc, clock) == before + 2


def test_end_without_start_changes_nothing(clock):
    svc = thinking(clock)
    clock.advance(3)
    svc.assistant_speech_ended(clock())
    assert elapsed(svc, clock) == 8


def test_stale_hold_is_released_after_cap(clock):
    """A client that vanishes mid-speech must not freeze thinking time forever."""
    svc = thinking(clock)
    svc.assistant_speech_started(clock())
    clock.advance(HOLD_CAP_SECONDS + 10)
    svc.tick(clock())
    assert svc.held is False
    assert elapsed(svc, clock) == 5 + 10  # only time beyond the cap counts


def test_release_client_holds(clock):
    svc = thinking(clock)
    svc.assistant_speech_started(clock())
    svc.speech_started(clock())
    clock.advance(4)
    svc.release_client_holds(clock())
    assert svc.held is False and svc.speaking is False
    clock.advance(2)
    assert elapsed(svc, clock) == 5 + 2


def test_pause_clears_holds_and_resume_starts_clean(clock):
    svc = thinking(clock)
    svc.assistant_speech_started(clock())
    svc.pause(clock())
    assert svc.held is False
    svc.resume(clock())
    assert svc.state == S.LISTENING and svc.recall_status(clock()) is None


def test_assistant_speech_ignored_when_paused(clock):
    svc = thinking(clock)
    svc.pause(clock())
    svc.assistant_speech_started(clock())
    assert svc.held is False


# ---- The learner speaking is not silent recall ----------------------------------------


def test_learner_speaking_holds_recall_countdown(clock):
    svc = thinking(clock, interval=15)
    clock.advance(9)  # 1 s before the first checkpoint
    svc.speech_started(clock())
    clock.advance(20)
    assert E.CONSENT_REQUESTED not in types(svc.tick(clock()))
    assert elapsed(svc, clock) == 14
    svc.speech_ended(clock())
    clock.advance(1)
    assert E.CONSENT_REQUESTED in types(svc.tick(clock()))


def test_duplicate_learner_speech_start_is_ignored(clock):
    svc = InterventionService("s1", timing())
    assert E.STUDENT_SPEECH_STARTED in types(svc.speech_started(clock()))
    assert svc.speech_started(clock()).events == []
    assert E.STUDENT_SPEECH_ENDED in types(svc.speech_ended(clock()))
    assert svc.speech_ended(clock()).events == []


def test_hold_spans_episode_opened_during_hold(clock):
    """Credit only the part of a hold that overlaps the episode."""
    svc = InterventionService("s1", timing())
    svc.speech_ended(clock())
    svc.assistant_speech_started(clock())
    clock.advance(3)
    svc.transcript("um, I forgot", clock())  # hesitation opens an episode mid-hold
    assert svc.state == S.THINKING
    clock.advance(4)
    svc.assistant_speech_ended(clock())
    assert elapsed(svc, clock) == 0
    clock.advance(2)
    assert elapsed(svc, clock) == 2


# ---- Speaking clock -------------------------------------------------------------------


def test_speaking_clock_counts_segments(clock):
    sc = SpeakingClock()
    sc.start(clock())
    clock.advance(4)
    assert sc.stop(clock()) == 4
    assert sc.stop(clock()) == 0  # no open segment


def test_speaking_clock_ignores_overlapping_starts(clock):
    sc = SpeakingClock()
    sc.start(clock())
    clock.advance(2)
    sc.start(clock())  # duplicate start must not restart or double-count
    clock.advance(3)
    assert sc.stop(clock()) == 5


def test_speaking_clock_caps_runaway_segment(clock):
    sc = SpeakingClock()
    sc.start(clock())
    clock.advance(MAX_SEGMENT_SECONDS * 30)
    assert sc.stop(clock()) == MAX_SEGMENT_SECONDS


def test_speaking_clock_never_negative(clock):
    sc = SpeakingClock()
    sc.start(clock())
    assert sc.stop(clock() - timedelta(seconds=5)) == 0


def test_assistant_speech_hold_with_default_threshold(clock):
    svc = InterventionService("s1", timing(pace="custom", interval=15, limit=1))
    svc.speech_started(clock())
    svc.speech_ended(clock())
    clock.advance(2)
    svc.assistant_speech_started(clock())
    clock.advance(20)
    assert svc.tick(clock()).events == []
    assert svc.state == S.LISTENING
    svc.assistant_speech_ended(clock())
    clock.advance(1)  # 3 s of real silence total (2 s before + 1 s after)
    svc.tick(clock())
    assert svc.state == S.THINKING
    assert round(elapsed(svc, clock), 1) == 3.0


def test_teach_back_survives_immediate_tick_with_default_threshold(clock):
    svc = InterventionService("s1", timing(), initial_state=S.ASSISTING)
    svc.assistance_delivered(1, "Try thinking about the midpoint.", clock())
    assert svc.state == S.TEACH_BACK
    assert svc.tick(clock()).events == []
    assert svc.state == S.TEACH_BACK
    clock.advance(1)
    svc.tick(clock())
    assert svc.state == S.THINKING
