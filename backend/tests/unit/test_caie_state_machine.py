"""CAIE state machine and intervention service behaviour."""

import pytest

from app.engines.intervention.consent_controller import ConsentInterpretation
from app.engines.intervention.intervention_service import InterventionService
from app.engines.intervention.intervention_state import TRANSITIONS, IllegalTransitionError, can_transition, transition
from app.schemas.enums import AssistanceLevel, ConsentDecision, ConsentSource
from app.schemas.enums import InterventionState as S
from app.schemas.events import SessionEventType as E
from tests.conftest import timing


def consent(decision: ConsentDecision, source=ConsentSource.BUTTON) -> ConsentInterpretation:
    return ConsentInterpretation(decision=decision, source=source, utterance=None)


def types(fx):
    return [e.type for e in fx.events]


def start_thinking(svc: InterventionService, clock) -> None:
    svc.speech_started(clock())
    svc.speech_ended(clock())
    clock.advance(5)  # past the 4 s silence threshold
    fx = svc.tick(clock())
    assert svc.state == S.THINKING
    assert E.RECALL_DETECTED in types(fx)


# ---- transition table -------------------------------------------------------------


def test_every_state_has_entry():
    assert set(TRANSITIONS) == set(S)


def test_completed_is_terminal():
    assert TRANSITIONS[S.COMPLETED] == frozenset()


@pytest.mark.parametrize("state", [s for s in S if s not in (S.COMPLETED,)])
def test_completion_reachable_from_all_non_terminal_states(state):
    assert can_transition(state, S.COMPLETED)


@pytest.mark.parametrize(
    ("src", "dst"),
    [
        (S.LISTENING, S.REQUESTING_CONSENT),
        (S.PAUSED, S.ASSISTING),
        (S.COMPLETED, S.LISTENING),
        (S.ASSISTING, S.REQUESTING_CONSENT),
    ],
)
def test_illegal_transitions_rejected(src, dst):
    with pytest.raises(IllegalTransitionError):
        transition(src, dst, "test")


# ---- timing --------------------------------------------------------------------------


def test_silence_opens_episode_and_requests_consent_at_interval(clock):
    svc = InterventionService("s1", timing(interval=15, limit=2))
    start_thinking(svc, clock)
    clock.advance(9)  # 14 s since speech ended
    assert types(svc.tick(clock())) == []
    clock.advance(1)  # 15 s
    fx = svc.tick(clock())
    assert svc.state == S.REQUESTING_CONSENT
    requested = [e for e in fx.events if e.type == E.CONSENT_REQUESTED][0]
    assert requested.payload["attempt"] == 1
    assert requested.payload["attempt_limit"] == 2
    assert requested.payload["max_wait_seconds"] == 45


def test_silence_is_never_consent(clock):
    svc = InterventionService("s1", timing(interval=15, limit=2))
    start_thinking(svc, clock)
    for _ in range(200):  # 200 seconds of silence
        clock.advance(1)
        fx = svc.tick(clock())
        assert fx.assistance is None
        assert E.INTERVENTION_STARTED not in types(fx)
    assert svc.state == S.WAITING_AGAIN
    episode = svc.episodes[-1]
    assert episode.attempts_made == 2  # never exceeds the limit
    assert episode.assistance_levels == []
    assert episode.decisions == [ConsentDecision.UNANSWERED, ConsentDecision.UNANSWERED]


@pytest.mark.parametrize(("interval", "limit"), [(15, 1), (15, 2), (45, 2), (120, 3)])
def test_request_count_and_timeout_match_formula(clock, interval, limit):
    svc = InterventionService("s1", timing(pace="custom", interval=interval, limit=limit))
    svc.speech_ended(clock())
    started = clock()
    clock.advance(4)
    svc.tick(clock())
    requests, timeout_at = 0, None
    for _ in range(interval * (limit + 2)):
        clock.advance(1)
        fx = svc.tick(clock())
        requests += types(fx).count(E.CONSENT_REQUESTED)
        if E.RECALL_TIMEOUT in types(fx):
            timeout_at = (clock() - started).total_seconds()
    assert requests == limit
    assert timeout_at == interval * (limit + 1)


def test_no_continues_waiting_then_asks_again(clock):
    svc = InterventionService("s1", timing(interval=15, limit=2))
    start_thinking(svc, clock)
    clock.advance(10)
    svc.tick(clock())
    fx = svc.consent(consent(ConsentDecision.NO), clock())
    assert svc.state == S.WAITING_AGAIN
    assert E.CONSENT_DENIED in types(fx)
    assert fx.assistance is None
    clock.advance(15)
    fx = svc.tick(clock())
    assert svc.state == S.REQUESTING_CONSENT
    assert [e for e in fx.events if e.type == E.CONSENT_REQUESTED][0].payload["attempt"] == 2


@pytest.mark.parametrize("decision", [ConsentDecision.NO, ConsentDecision.WAIT, ConsentDecision.UNCLEAR])
def test_non_granting_decisions_never_assist(clock, decision):
    svc = InterventionService("s1", timing())
    start_thinking(svc, clock)
    clock.advance(10)
    svc.tick(clock())
    fx = svc.consent(consent(decision), clock())
    assert fx.assistance is None
    assert svc.state == S.WAITING_AGAIN


@pytest.mark.parametrize(
    ("decision", "level"),
    [
        (ConsentDecision.YES, AssistanceLevel.SOCRATIC_QUESTION),
        (ConsentDecision.HELP_ME, AssistanceLevel.SOCRATIC_QUESTION),
        (ConsentDecision.EXPLICIT_ANSWER_REQUEST, AssistanceLevel.FULL_EXPLANATION),
    ],
)
def test_granting_decisions_assist(clock, decision, level):
    svc = InterventionService("s1", timing())
    start_thinking(svc, clock)
    clock.advance(10)
    svc.tick(clock())
    fx = svc.consent(consent(decision), clock())
    assert svc.state == S.ASSISTING
    assert fx.assistance is not None and fx.assistance.level == level
    assert E.CONSENT_GRANTED in types(fx) and E.INTERVENTION_STARTED in types(fx)


def test_progressive_scaffolding_levels_escalate(clock):
    svc = InterventionService("s1", timing(interval=15, limit=3, pace="custom"))
    start_thinking(svc, clock)
    levels = []
    # The first grant answers an open request; afterwards the learner asks for
    # more help explicitly (a bare "yes" with no open request grants nothing).
    clock.advance(10)
    svc.tick(clock())
    assert svc.state == S.REQUESTING_CONSENT
    for decision in (ConsentDecision.YES, ConsentDecision.HELP_ME, ConsentDecision.HELP_ME, ConsentDecision.HELP_ME):
        fx = svc.consent(consent(decision), clock())
        levels.append(fx.assistance.level)
        svc.assistance_delivered(fx.assistance.level, "msg", clock())
        assert svc.state == S.TEACH_BACK
    assert levels == [
        AssistanceLevel.SOCRATIC_QUESTION,
        AssistanceLevel.HINT,
        AssistanceLevel.PARTIAL_EXPLANATION,
        AssistanceLevel.FULL_EXPLANATION,
    ]


def test_spontaneous_help_request_in_speech_grants(clock):
    svc = InterventionService("s1", timing())
    fx = svc.transcript("I think it uses sunlight but can you help me", clock())
    assert svc.state == S.ASSISTING
    assert fx.assistance is not None


def test_explicit_forgetting_opens_episode_without_assisting(clock):
    svc = InterventionService("s1", timing())
    fx = svc.transcript("and then it goes to the, um, I forgot what it's called", clock())
    assert svc.state == S.THINKING
    assert fx.assistance is None


def test_learner_recovering_closes_episode(clock):
    svc = InterventionService("s1", timing())
    start_thinking(svc, clock)
    svc.transcript("Oh right, the chloroplast absorbs light energy", clock())
    assert svc.state == S.LISTENING
    assert svc.episodes[-1].resolution == "self_recovered"


def test_teach_back_completes_to_listening(clock):
    svc = InterventionService("s1", timing())
    svc.transcript("help me", clock())
    svc.assistance_delivered(AssistanceLevel.SOCRATIC_QUESTION, "q", clock())
    svc.transcript("Plants use carbon dioxide and water to make glucose", clock())
    assert svc.state == S.LISTENING


def test_timeout_skip_concept(clock):
    svc = InterventionService("s1", timing(interval=15, limit=1, timeout="skip_concept"))
    start_thinking(svc, clock)
    seen_skip = False
    for _ in range(40):
        clock.advance(1)
        fx = svc.tick(clock())
        seen_skip |= fx.skip_concept
        assert fx.assistance is None
    assert seen_skip and svc.state == S.LISTENING


def test_timeout_pause_session(clock):
    svc = InterventionService("s1", timing(interval=15, limit=1, timeout="pause_session"))
    start_thinking(svc, clock)
    paused = False
    for _ in range(40):
        clock.advance(1)
        paused |= svc.tick(clock()).pause_session
    assert paused and svc.state == S.PAUSED


def test_pause_resume_and_complete(clock):
    svc = InterventionService("s1", timing())
    start_thinking(svc, clock)
    assert E.SESSION_PAUSED in types(svc.pause(clock()))
    assert svc.state == S.PAUSED
    assert svc.tick(clock.advance(100)).events == []  # timers frozen while paused
    assert E.SESSION_RESUMED in types(svc.resume(clock()))
    assert svc.state == S.LISTENING
    assert E.SESSION_COMPLETED in types(svc.complete(clock()))
    assert svc.state == S.COMPLETED
    assert svc.transcript("help me", clock()).events == []  # inert once completed


def test_no_without_open_request_is_noop(clock):
    svc = InterventionService("s1", timing())
    fx = svc.consent(consent(ConsentDecision.NO), clock())
    assert fx.events == [] and svc.state == S.LISTENING


@pytest.mark.parametrize("state_setup", ["teach_back", "thinking", "waiting_again"])
def test_yes_without_open_request_grants_nothing(clock, state_setup):
    """'Yes' answers a question; a duplicated or late 'yes' must not grant help."""
    svc = InterventionService("s1", timing(interval=15, limit=2))
    start_thinking(svc, clock)
    if state_setup == "teach_back":
        clock.advance(10)
        svc.tick(clock())
        fx = svc.consent(consent(ConsentDecision.YES), clock())
        svc.assistance_delivered(fx.assistance.level, "q", clock())
    elif state_setup == "waiting_again":
        clock.advance(10)
        svc.tick(clock())
        svc.consent(consent(ConsentDecision.NO), clock())
    before = svc.state
    fx = svc.consent(consent(ConsentDecision.YES), clock())
    assert fx.assistance is None and fx.events == [] and svc.state == before


def test_explicit_requests_grant_without_open_request(clock):
    svc = InterventionService("s1", timing(interval=15, limit=2))
    start_thinking(svc, clock)
    fx = svc.consent(consent(ConsentDecision.EXPLICIT_ANSWER_REQUEST, ConsentSource.TEXT), clock())
    assert fx.assistance is not None and fx.assistance.level == AssistanceLevel.FULL_EXPLANATION
