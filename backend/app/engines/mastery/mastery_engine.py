"""Concept Mastery Engine.

Classifies how each concept was understood — not a single score:

    independent          explained fully without help
    self_corrected       a misconception was corrected without help
    hint_assisted        recalled after a Socratic question or hint (levels 1–2)
    explanation_assisted understood after a partial/full explanation (levels 3–4)
    needs_revision       incomplete, or a misconception remains open
    not_covered          never addressed
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.schemas.enums import AssistanceLevel, ConceptOutcome

COMPLETE_THRESHOLD = 0.7
PARTIAL_THRESHOLD = 0.5

# Contribution of each outcome to a 0..1 mastery estimate.
OUTCOME_WEIGHT: dict[ConceptOutcome, float] = {
    ConceptOutcome.INDEPENDENT: 1.0,
    ConceptOutcome.SELF_CORRECTED: 0.9,
    ConceptOutcome.HINT_ASSISTED: 0.75,
    ConceptOutcome.EXPLANATION_ASSISTED: 0.5,
    ConceptOutcome.NEEDS_REVISION: 0.2,
    ConceptOutcome.NOT_COVERED: 0.0,
}


@dataclass(slots=True)
class ConceptMasteryInput:
    concept_id: str
    completeness: float = 0.0
    correctness: float = 1.0
    addressed: bool = False
    assistance_levels: list[AssistanceLevel] = field(default_factory=list)
    misconceptions_detected: int = 0
    misconceptions_self_corrected: int = 0
    misconceptions_open: int = 0
    skipped: bool = False


class MasteryEngine:
    def classify(self, item: ConceptMasteryInput) -> ConceptOutcome:
        if not item.addressed and not item.assistance_levels and not item.skipped:
            return ConceptOutcome.NOT_COVERED
        if item.skipped or item.misconceptions_open > 0:
            return ConceptOutcome.NEEDS_REVISION

        highest = max((lvl.value for lvl in item.assistance_levels), default=0)
        if highest >= AssistanceLevel.PARTIAL_EXPLANATION.value:
            return (
                ConceptOutcome.EXPLANATION_ASSISTED if item.completeness >= PARTIAL_THRESHOLD else ConceptOutcome.NEEDS_REVISION
            )
        if highest >= AssistanceLevel.SOCRATIC_QUESTION.value:
            return ConceptOutcome.HINT_ASSISTED if item.completeness >= PARTIAL_THRESHOLD else ConceptOutcome.NEEDS_REVISION
        if item.completeness >= COMPLETE_THRESHOLD and item.correctness >= COMPLETE_THRESHOLD:
            if item.misconceptions_self_corrected > 0:
                return ConceptOutcome.SELF_CORRECTED
            return ConceptOutcome.INDEPENDENT
        if item.misconceptions_self_corrected > 0 and item.completeness >= PARTIAL_THRESHOLD:
            return ConceptOutcome.SELF_CORRECTED
        return ConceptOutcome.NEEDS_REVISION

    def mastery_score(self, outcome: ConceptOutcome, completeness: float, correctness: float) -> float:
        base = OUTCOME_WEIGHT[outcome]
        return round(base * (0.5 + 0.25 * completeness + 0.25 * correctness), 3)
