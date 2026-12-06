"""Shared domain enumerations.

These are the vocabulary shared by engines, the orchestrator, the API, the
database (CHECK constraints) and the frontend (``frontend/src/types/api.ts``).
Changing a value is a contract change: update all four.
"""

from __future__ import annotations

from enum import Enum


class SessionStatus(str, Enum):
    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETED = "completed"


class InterventionState(str, Enum):
    """CAIE states. See docs/state-machine.md."""

    LISTENING = "LISTENING"
    THINKING = "THINKING"
    REQUESTING_CONSENT = "REQUESTING_CONSENT"
    WAITING_AGAIN = "WAITING_AGAIN"
    ASSISTING = "ASSISTING"
    TEACH_BACK = "TEACH_BACK"
    PAUSED = "PAUSED"
    COMPLETED = "COMPLETED"


class ConsentDecision(str, Enum):
    """How a learner's response to a permission request was interpreted."""

    YES = "yes"
    NO = "no"
    WAIT = "wait"
    HELP_ME = "help_me"
    EXPLICIT_ANSWER_REQUEST = "explicit_answer_request"
    UNANSWERED = "unanswered"
    UNCLEAR = "unclear"

    @property
    def grants_assistance(self) -> bool:
        return self in GRANTING_DECISIONS


GRANTING_DECISIONS = frozenset({ConsentDecision.YES, ConsentDecision.HELP_ME, ConsentDecision.EXPLICIT_ANSWER_REQUEST})

# Audit-log value for an explanation the learner did not ask for: their
# "When the time is up" setting is "explain automatically" and T_max passed.
# Deliberately not a ConsentDecision, so no client can ever submit it.
TIMEOUT_AUTO_EXPLAIN = "timeout_auto_explain"


class ConsentSource(str, Enum):
    BUTTON = "button"
    VOICE = "voice"
    TEXT = "text"


class AssistanceLevel(int, Enum):
    """Progressive scaffolding levels, from least to most revealing."""

    SOCRATIC_QUESTION = 1
    HINT = 2
    PARTIAL_EXPLANATION = 3
    FULL_EXPLANATION = 4


# Message kind for a scaffold at each level, so the transcript can name the
# help actually given (the same label the concept panel and report use).
SCAFFOLD_MESSAGE_KIND: dict[AssistanceLevel, str] = {
    AssistanceLevel.SOCRATIC_QUESTION: "scaffold_socratic",
    AssistanceLevel.HINT: "scaffold_hint",
    AssistanceLevel.PARTIAL_EXPLANATION: "scaffold_partial",
    AssistanceLevel.FULL_EXPLANATION: "scaffold_full",
}


class RecallSignalKind(str, Enum):
    SILENCE = "silence"
    HESITATION = "hesitation"
    EXPLICIT_FORGETTING = "explicit_forgetting"
    HELP_REQUEST = "help_request"
    ANSWER_REQUEST = "answer_request"


class ConceptOutcome(str, Enum):
    INDEPENDENT = "independent"
    HINT_ASSISTED = "hint_assisted"
    SELF_CORRECTED = "self_corrected"
    EXPLANATION_ASSISTED = "explanation_assisted"
    NEEDS_REVISION = "needs_revision"
    NOT_COVERED = "not_covered"


class MessageRole(str, Enum):
    STUDENT = "student"
    ASSISTANT = "assistant"
    SYSTEM = "system"
