"""Misconception Detection Engine.

Detection is grounded in the topic's curated misconception list. Gemini may
propose findings, but only ids that exist in the knowledge base are accepted
and deduplicated. The tracker records when an open misconception is later
corrected and whether that happened with or without assistance.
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
                found.append(
                    DetectedMisconception(
                        misconception_id=m.id,
                        concept_id=m.concept_id,
                        evidence=hits[0],
                        incorrect_claim=m.statement,
                        underlying_error=m.statement,
                        correct_understanding=m.correction,
                        why_incorrect=f"This conflicts with the reference concept: {m.correction}",
                        suggested_remediation=f"Ask a targeted question contrasting '{hits[0]}' with: {m.correction}",
                        confidence=0.75,
                        severity="medium",
                    )
                )
        return found

    def validate(
        self,
        topic: TopicDetail,
        proposed: list[tuple[str, str]] | list[dict[str, object]],
    ) -> list[DetectedMisconception]:
        """Accept AI-proposed findings that exist in the topic, deduplicated by id."""
        known = {m.id: m for m in topic.misconceptions}
        seen_ids: set[str] = set()
        accepted: list[DetectedMisconception] = []
        for item in proposed:
            if isinstance(item, tuple):
                misconception_id, evidence = item
                extra: dict[str, object] = {}
            else:
                misconception_id = str(item.get("misconception_id", ""))
                evidence = str(item.get("evidence", ""))
                extra = item
            definition = known.get(misconception_id)
            if not definition or definition.id in seen_ids:
                continue
            seen_ids.add(definition.id)
            accepted.append(
                DetectedMisconception(
                    misconception_id=definition.id,
                    concept_id=definition.concept_id,
                    evidence=evidence[:300],
                    incorrect_claim=str(extra.get("incorrect_claim") or definition.statement)[:300],
                    underlying_error=str(extra.get("underlying_error") or definition.statement)[:300],
                    correct_understanding=str(extra.get("correct_understanding") or definition.correction)[:300],
                    why_incorrect=str(extra.get("why_incorrect") or "")[:300],
                    suggested_remediation=str(extra.get("suggested_next_action") or "")[:300],
                    confidence=float(extra.get("confidence", 0.8)),  # type: ignore[arg-type]
                    severity=str(extra.get("severity") or "medium"),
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
