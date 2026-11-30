"""Recall-difficulty detection.

Signals that a learner may be struggling to recall something:

* **silence** — no speech for ``silence_threshold_seconds`` after speaking;
* **hesitation** — the segment trails off into fillers ("um…", "the, uh");
* **explicit forgetting** — "I forgot", "what's it called";
* **help / answer request** — "help me", "just tell me".

Only the last kind can lead straight to assistance (it IS a request). All
others merely open a recall episode in which the CAIE asks permission.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.engines.intervention.consent_controller import detect_assistance_request, normalize
from app.schemas.enums import ConsentDecision, RecallSignalKind

DEFAULT_SILENCE_THRESHOLD_SECONDS = 0.0

_FORGETTING = re.compile(
    r"\b(?:i (?:forgot|forget)|i (?:don'?t|do not|can'?t|cannot) (?:remember|recall)|"
    r"what(?:'s| is) it called|tip of my tongue|i (?:don'?t|do not) know|i'?m not sure what)\b"
)
_FILLERS = {"um", "uh", "umm", "uhh", "hmm", "er", "erm", "like"}
_TRAILING = {"the", "a", "an", "and", "so", "is", "of", "to"}


@dataclass(frozen=True, slots=True)
class RecallSignal:
    kind: RecallSignalKind
    confidence: float
    evidence: str

    @property
    def is_request(self) -> bool:
        return self.kind in (RecallSignalKind.HELP_REQUEST, RecallSignalKind.ANSWER_REQUEST)


class RecallDetector:
    def __init__(self, silence_threshold_seconds: float = DEFAULT_SILENCE_THRESHOLD_SECONDS) -> None:
        self.silence_threshold_seconds = silence_threshold_seconds

    def analyze_transcript(self, text: str) -> RecallSignal | None:
        norm = normalize(text)
        if not norm:
            return None

        request = detect_assistance_request(norm)
        if request == ConsentDecision.EXPLICIT_ANSWER_REQUEST:
            return RecallSignal(RecallSignalKind.ANSWER_REQUEST, 0.95, text)
        if request == ConsentDecision.HELP_ME:
            return RecallSignal(RecallSignalKind.HELP_REQUEST, 0.9, text)

        if _FORGETTING.search(norm):
            return RecallSignal(RecallSignalKind.EXPLICIT_FORGETTING, 0.85, text)

        words = norm.split()
        tail = words[-3:]
        filler_ratio = sum(w in _FILLERS for w in words) / len(words)
        if (tail and tail[-1] in _FILLERS) or (len(words) >= 3 and tail[-1] in _TRAILING and tail[-2] in _FILLERS):
            return RecallSignal(RecallSignalKind.HESITATION, 0.6, text)
        if len(words) >= 5 and filler_ratio >= 0.3:
            return RecallSignal(RecallSignalKind.HESITATION, 0.5, text)
        return None

    def analyze_silence(self, silent_for_seconds: float) -> RecallSignal | None:
        if silent_for_seconds >= self.silence_threshold_seconds:
            confidence = min(0.9, 0.4 + silent_for_seconds / 30)
            return RecallSignal(RecallSignalKind.SILENCE, round(confidence, 2), f"{silent_for_seconds:.1f}s of silence")
        return None
