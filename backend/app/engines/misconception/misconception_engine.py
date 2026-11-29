"""Misconception Detection Engine.

Detection is grounded in the topic's curated misconception list. Gemini may
propose findings, but only ids that exist in the knowledge base are accepted.
The tracker records when an open misconception is later corrected and
whether that happened with or without assistance.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.engines.text import count_matches, normalize_text
from app.schemas.learning import DetectedMisconception
from app.schemas.topics import MisconceptionDefinition, TopicDetail


class MisconceptionDetector:
    def detect(self, topic: TopicDetail, text: str) -> list[DetectedMisconception]:
        norm = normalize_text(text)
        found: list[DetectedMisconception] = []
        for m in topic.misconceptions:
            hits = count_matches(norm, m.indicators)
            if hits:
                found.append(DetectedMisconception(misconception_id=m.id, concept_id=m.concept_id, evidence=hits[0]))
        return found

    def validate(self, topic: TopicDetail, proposed: list[tuple[str, str]]) -> list[DetectedMisconception]:
        """Accept AI-proposed (misconception_id, evidence) pairs that exist in the topic."""
        known = {m.id: m for m in topic.misconceptions}
        accepted: list[DetectedMisconception] = []
        for misconception_id, evidence in proposed:
            definition = known.get(misconception_id)
            if definition:
                accepted.append(
                    DetectedMisconception(
                        misconception_id=definition.id, concept_id=definition.concept_id, evidence=evidence[:300]
                    )
                )
        return accepted


@dataclass(slots=True)
class TrackedMisconception:
    definition: MisconceptionDefinition
    detected_at: datetime
    evidence: str
    resolved_at: datetime | None = None
    resolved_with_assistance: bool | None = None

    @property
    def resolved(self) -> bool:
        return self.resolved_at is not None


class MisconceptionTracker:
    def __init__(self) -> None:
        self.items: dict[str, TrackedMisconception] = {}

    def record(self, definition: MisconceptionDefinition, evidence: str, now: datetime) -> bool:
        """Returns True if this is a new (or re-opened) misconception."""
        existing = self.items.get(definition.id)
        if existing and not existing.resolved:
            return False
        self.items[definition.id] = TrackedMisconception(definition=definition, detected_at=now, evidence=evidence)
        return True

    def resolve_for_concept(
        self, concept_id: str, still_present: set[str], assisted: bool, now: datetime
    ) -> list[TrackedMisconception]:
        resolved: list[TrackedMisconception] = []
        for item in self.items.values():
            if item.definition.concept_id == concept_id and not item.resolved and item.definition.id not in still_present:
                item.resolved_at = now
                item.resolved_with_assistance = assisted
                resolved.append(item)
        return resolved

    def open_for_concept(self, concept_id: str) -> list[TrackedMisconception]:
        return [i for i in self.items.values() if i.definition.concept_id == concept_id and not i.resolved]
