"""Consent recognition.

Interprets a learner's answer to a permission request. This is
deliberately deterministic and conservative — consent is never inferred by
the LLM, and anything ambiguous resolves to a decision that does NOT grant
assistance:

    yes / help me / explicit answer request  -> assistance granted
    no / wait / unanswered / unclear         -> keep waiting

Silence (empty input) is ``UNANSWERED`` and never consent.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.schemas.enums import ConsentDecision, ConsentSource


def _rx(*patterns: str) -> re.Pattern[str]:
    return re.compile("|".join(rf"(?:\b{p}\b)" for p in patterns))


# Negated requests ("don't tell me", "no need to help") are removed before
# looking for positive phrases, so "don't help me" cannot match "help me".
_NEGATED_ASSISTANCE = _rx(
    r"(?:don'?t|do not|dont|no need to|not)\s+(?:\w+\s+){0,2}(?:help|tell|give|explain|show|say)(?:\s+(?:me|it|the answer))*",
)

_EXPLICIT_ANSWER = _rx(
    r"just tell me",
    r"tell me the answer",
    r"what(?:'s| is) the answer",
    r"give me the answer",
    r"show me the answer",
    r"just explain(?: it)?",
    r"explain it(?: to me)?",
    r"tell me what it is",
)
_HELP_ME = _rx(
    r"help me",
    r"i need (?:some )?help",
    r"(?:i'?m|i am|im) stuck",
    r"give me a hint",
    r"(?:a|one) hint",
    r"can you help",
    r"please help",
    r"i give up",
)
_WAIT = _rx(
    r"wait",
    r"hold on",
    r"hang on",
    r"one (?:sec|second|moment|minute)",
    r"give me (?:a )?(?:sec|second|moment|minute)",
    r"let me think",
    r"still thinking",
    r"not yet",
)
_NO = _rx(
    r"no",
    r"nope",
    r"nah",
    r"no thanks",
    r"i'?ll try",
    r"i will try",
    r"let me try",
    r"i(?:'ve)? got (?:it|this)",
    r"i can do (?:it|this)",
    r"don'?t",
    r"do not",
)
_YES = _rx(
    r"yes",
    r"yeah",
    r"yep",
    r"yup",
    r"sure",
    r"okay",
    r"ok",
    r"please",
    r"go ahead",
    r"alright",
    r"of course",
    r"definitely",
)


def normalize(utterance: str) -> str:
    text = utterance.lower().replace("’", "'")
    text = re.sub(r"[^\w\s']", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def interpret_utterance(utterance: str | None) -> ConsentDecision:
    if utterance is None or not normalize(utterance):
        return ConsentDecision.UNANSWERED

    text = normalize(utterance)
    negated = bool(_NEGATED_ASSISTANCE.search(text))
    positive_text = _NEGATED_ASSISTANCE.sub(" ", text)

    positives: list[ConsentDecision] = []
    if _EXPLICIT_ANSWER.search(positive_text):
        positives.append(ConsentDecision.EXPLICIT_ANSWER_REQUEST)
    if _HELP_ME.search(positive_text):
        positives.append(ConsentDecision.HELP_ME)
    if _YES.search(positive_text):
        positives.append(ConsentDecision.YES)

    negatives: list[ConsentDecision] = []
    if _WAIT.search(text):
        negatives.append(ConsentDecision.WAIT)
    if negated or _NO.search(text):
        negatives.append(ConsentDecision.NO)

    if positives and negatives:
        return ConsentDecision.UNCLEAR
    if positives:
        return positives[0]  # ordered by strength: explicit > help > yes
    if negatives:
        return negatives[0]  # WAIT is more specific than NO
    return ConsentDecision.UNCLEAR


def detect_assistance_request(utterance: str) -> ConsentDecision | None:
    """Detect an unprompted request for help inside ordinary explanation speech.

    Only the strong forms count (``help me``, ``just tell me``); a bare "yes"
    or "okay" mid-explanation is not a request for help.
    """
    text = _NEGATED_ASSISTANCE.sub(" ", normalize(utterance))
    if _EXPLICIT_ANSWER.search(text):
        return ConsentDecision.EXPLICIT_ANSWER_REQUEST
    if _HELP_ME.search(text):
        return ConsentDecision.HELP_ME
    return None


@dataclass(frozen=True, slots=True)
class ConsentInterpretation:
    decision: ConsentDecision
    source: ConsentSource
    utterance: str | None

    @property
    def granted(self) -> bool:
        return self.decision.grants_assistance


class ConsentController:
    """Resolves button presses and utterances into a ConsentInterpretation."""

    def resolve(
        self,
        *,
        decision: ConsentDecision | None,
        utterance: str | None,
        source: ConsentSource,
    ) -> ConsentInterpretation:
        if decision is not None:
            if decision in (ConsentDecision.UNANSWERED, ConsentDecision.UNCLEAR):
                raise ValueError("UNANSWERED/UNCLEAR cannot be submitted explicitly")
            return ConsentInterpretation(decision=decision, source=source, utterance=utterance)
        return ConsentInterpretation(decision=interpret_utterance(utterance), source=source, utterance=utterance)
