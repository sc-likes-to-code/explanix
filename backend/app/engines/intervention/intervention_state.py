"""CAIE state machine: the explicit set of allowed state transitions.

The table is the single source of truth. Any transition not listed raises
``IllegalTransitionError``; callers never assign ``state`` directly.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.schemas.enums import InterventionState as S


class IllegalTransitionError(ValueError):
    def __init__(self, current: S, target: S) -> None:
        super().__init__(f"Illegal CAIE transition {current.value} -> {target.value}")
        self.current = current
        self.target = target


# PAUSED and COMPLETED are reachable from every active state; listed explicitly below.
_ACTIVE = {S.LISTENING, S.THINKING, S.REQUESTING_CONSENT, S.WAITING_AGAIN, S.ASSISTING, S.TEACH_BACK}

_BASE_TRANSITIONS: dict[S, frozenset[S]] = {
    # Student falls silent / hesitates -> THINKING. Explicit help -> ASSISTING.
    S.LISTENING: frozenset({S.THINKING, S.ASSISTING}),
    # Thinking interval elapses -> ask. Student resumes -> LISTENING.
    # Explicit help request -> ASSISTING. Timeout(skip) -> LISTENING on next concept.
    S.THINKING: frozenset({S.REQUESTING_CONSENT, S.LISTENING, S.ASSISTING}),
    # YES/HELP -> ASSISTING. NO/WAIT/UNANSWERED -> WAITING_AGAIN. Student resumes -> LISTENING.
    S.REQUESTING_CONSENT: frozenset({S.ASSISTING, S.WAITING_AGAIN, S.LISTENING}),
    # Next interval elapses -> ask again (if attempts remain). Student resumes -> LISTENING.
    S.WAITING_AGAIN: frozenset({S.REQUESTING_CONSENT, S.LISTENING, S.ASSISTING}),
    # Assistance delivered -> ask the learner to teach it back.
    S.ASSISTING: frozenset({S.TEACH_BACK, S.LISTENING}),
    # Learner re-explains -> LISTENING. Learner stalls again -> THINKING. More help -> ASSISTING.
    S.TEACH_BACK: frozenset({S.LISTENING, S.THINKING, S.ASSISTING}),
    S.PAUSED: frozenset({S.LISTENING}),
    S.COMPLETED: frozenset(),
}


def _with_global_exits(state: S, targets: frozenset[S]) -> frozenset[S]:
    if state in _ACTIVE:
        return targets | {S.PAUSED, S.COMPLETED}
    if state == S.PAUSED:
        return targets | {S.COMPLETED}
    return targets


TRANSITIONS: dict[S, frozenset[S]] = {state: _with_global_exits(state, targets) for state, targets in _BASE_TRANSITIONS.items()}


def can_transition(current: S, target: S) -> bool:
    return target in TRANSITIONS[current]


@dataclass(frozen=True, slots=True)
class Transition:
    previous: S
    current: S
    reason: str


def transition(current: S, target: S, reason: str) -> Transition:
    if not can_transition(current, target):
        raise IllegalTransitionError(current, target)
    return Transition(previous=current, current=target, reason=reason)


def is_active(state: S) -> bool:
    return state in _ACTIVE


def is_in_recall_episode(state: S) -> bool:
    return state in {S.THINKING, S.REQUESTING_CONSENT, S.WAITING_AGAIN}
