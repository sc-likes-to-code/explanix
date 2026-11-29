"""Intervention policy: pure decisions, no side effects.

The policy answers three questions:

1. Given the timer, should we ask for permission now / apply the timeout?
2. Given a consent interpretation, is assistance authorised and at which level?
3. Is an AI-recommended intervention permitted? (Gemini may *suggest*; the
   policy decides.)
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from app.engines.intervention.intervention_state import is_in_recall_episode
from app.engines.intervention.recall_timer import RecallTimer
from app.schemas.enums import AssistanceLevel, ConsentDecision, InterventionState


class PolicyAction(str, Enum):
    NONE = "none"
    REQUEST_CONSENT = "request_consent"
    CONTINUE_WAITING = "continue_waiting"
    GRANT_ASSISTANCE = "grant_assistance"
    APPLY_TIMEOUT = "apply_timeout"


@dataclass(frozen=True, slots=True)
class PolicyDecision:
    action: PolicyAction
    reason: str
    level: AssistanceLevel | None = None


class InterventionPolicy:
    def on_tick(
        self,
        *,
        state: InterventionState,
        timer: RecallTimer,
        attempts_made: int,
        timeout_applied: bool,
        now: datetime,
    ) -> PolicyDecision:
        if not is_in_recall_episode(state):
            return PolicyDecision(PolicyAction.NONE, "not in a recall episode")
        if timer.timed_out(now):
            if timeout_applied:
                return PolicyDecision(PolicyAction.CONTINUE_WAITING, "timeout already applied")
            return PolicyDecision(PolicyAction.APPLY_TIMEOUT, "maximum wait time reached")
        if timer.requests_due(now) > attempts_made:
            return PolicyDecision(PolicyAction.REQUEST_CONSENT, f"checkpoint {attempts_made + 1} reached")
        return PolicyDecision(PolicyAction.NONE, "within thinking interval")

    def on_consent(self, *, decision: ConsentDecision, previous_level: AssistanceLevel | None) -> PolicyDecision:
        if not decision.grants_assistance:
            # NO, WAIT, UNANSWERED and UNCLEAR all mean: keep waiting quietly.
            return PolicyDecision(PolicyAction.CONTINUE_WAITING, f"consent not granted ({decision.value})")
        return PolicyDecision(
            PolicyAction.GRANT_ASSISTANCE,
            f"consent granted ({decision.value})",
            level=self.next_level(previous_level, decision),
        )

    @staticmethod
    def next_level(previous: AssistanceLevel | None, decision: ConsentDecision) -> AssistanceLevel:
        """Progressive scaffolding: each grant reveals a little more.

        An explicit request for the answer allows direct assistance.
        """
        if decision == ConsentDecision.EXPLICIT_ANSWER_REQUEST:
            return AssistanceLevel.FULL_EXPLANATION
        if previous is None:
            return AssistanceLevel.SOCRATIC_QUESTION
        return AssistanceLevel(min(previous.value + 1, AssistanceLevel.FULL_EXPLANATION.value))

    @staticmethod
    def authorize_ai_recommendation(
        *, recommended: AssistanceLevel, authorized: AssistanceLevel | None
    ) -> AssistanceLevel | None:
        """Clamp an AI-recommended level to what the learner authorised.

        Returns None when no assistance is authorised at all.
        """
        if authorized is None:
            return None
        return AssistanceLevel(min(recommended.value, authorized.value))
