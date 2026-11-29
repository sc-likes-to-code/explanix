"""Knowledge-Grounded Evaluation Engine.

Two implementations behind one interface:

* ``HeuristicEvaluator`` — deterministic keyword grounding against the
  knowledge base. Always available; used in tests and as the fallback.
* ``AIEvaluator`` — Gemini analysis, validated against the knowledge base
  (unknown concept/point/misconception ids are discarded).

``EvaluationEngine`` tries the AI evaluator and falls back on any error.
"""

from __future__ import annotations

from typing import Protocol

from app.ai.context import ConversationContext
from app.ai.provider import AIProviderError
from app.ai.reasoning_service import ReasoningService
from app.core.logging import get_logger
from app.engines.misconception.misconception_engine import MisconceptionDetector
from app.engines.text import count_matches, normalize_text
from app.schemas.learning import ConceptEvaluation, ExplanationEvaluation
from app.schemas.topics import TopicDetail

logger = get_logger(__name__)

MISCONCEPTION_CORRECTNESS_PENALTY = 0.4


class Evaluator(Protocol):
    async def evaluate(
        self, topic: TopicDetail, context: ConversationContext, focus_concept_id: str | None
    ) -> ExplanationEvaluation: ...


class HeuristicEvaluator:
    def __init__(self, detector: MisconceptionDetector | None = None) -> None:
        self.detector = detector or MisconceptionDetector()

    def evaluate_text(self, topic: TopicDetail, text: str, latest: str | None = None) -> ExplanationEvaluation:
        """Coverage accumulates over ``text`` (everything said so far); misconceptions
        are judged on ``latest`` only, so a corrected misconception stops counting."""
        norm = normalize_text(text)
        misconceptions = self.detector.detect(topic, latest if latest is not None else text)
        penalised = {m.concept_id for m in misconceptions}
        concepts: list[ConceptEvaluation] = []
        for concept in topic.concepts:
            covered, missing = [], []
            for point in concept.expected_points:
                hits = count_matches(norm, point.keywords)
                (covered if len(hits) >= point.min_matches else missing).append(point.id)
            if not covered and concept.id not in penalised:
                continue  # concept not addressed
            completeness = len(covered) / len(concept.expected_points)
            correctness = 1.0 - (MISCONCEPTION_CORRECTNESS_PENALTY if concept.id in penalised else 0.0)
            concepts.append(
                ConceptEvaluation(
                    concept_id=concept.id,
                    covered_point_ids=covered,
                    missing_point_ids=missing,
                    correctness=round(correctness, 2),
                    completeness=round(completeness, 2),
                )
            )
        return ExplanationEvaluation(source="heuristic", concepts=concepts, misconceptions=misconceptions)

    async def evaluate(
        self, topic: TopicDetail, context: ConversationContext, focus_concept_id: str | None
    ) -> ExplanationEvaluation:
        return self.evaluate_text(topic, context.student_text(), context.latest_student_text())


class AIEvaluator:
    def __init__(self, reasoning: ReasoningService, detector: MisconceptionDetector | None = None) -> None:
        self.reasoning = reasoning
        self.detector = detector or MisconceptionDetector()

    async def evaluate(
        self, topic: TopicDetail, context: ConversationContext, focus_concept_id: str | None
    ) -> ExplanationEvaluation:
        analysis = await self.reasoning.analyze_explanation(topic, context, focus_concept_id)
        concepts_by_id = {c.id: c for c in topic.concepts}
        concepts: list[ConceptEvaluation] = []
        for item in analysis.concepts:
            concept = concepts_by_id.get(item.concept_id)
            if concept is None:
                continue
            valid_points = {p.id for p in concept.expected_points}
            covered = [p for p in dict.fromkeys(item.covered_point_ids) if p in valid_points]
            missing = [p for p in valid_points if p not in covered]
            concepts.append(
                ConceptEvaluation(
                    concept_id=concept.id,
                    covered_point_ids=covered,
                    missing_point_ids=sorted(missing),
                    correctness=round(item.correctness, 2),
                    completeness=round(len(covered) / len(valid_points), 2),
                )
            )
        misconceptions = self.detector.validate(topic, [(m.misconception_id, m.evidence) for m in analysis.misconceptions])
        return ExplanationEvaluation(
            source="gemini", concepts=concepts, misconceptions=misconceptions, feedback=analysis.feedback
        )


class EvaluationEngine:
    def __init__(self, primary: Evaluator | None, fallback: HeuristicEvaluator | None = None) -> None:
        self.primary = primary
        self.fallback = fallback or HeuristicEvaluator()

    async def evaluate(
        self, topic: TopicDetail, context: ConversationContext, focus_concept_id: str | None
    ) -> ExplanationEvaluation:
        if self.primary is not None:
            try:
                return await self.primary.evaluate(topic, context, focus_concept_id)
            except AIProviderError as exc:
                logger.info("evaluation_fallback", extra={"reason": str(exc)})
        return await self.fallback.evaluate(topic, context, focus_concept_id)
