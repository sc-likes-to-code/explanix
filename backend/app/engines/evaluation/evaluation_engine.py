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

    def evaluate_text(
        self,
        topic: TopicDetail,
        text: str,
        latest: str | None = None,
        *,
        focus_concept_id: str | None = None,
        delivered_hints: list[str] | None = None,
    ) -> ExplanationEvaluation:
        """Coverage accumulates over ``text`` (everything said so far); misconceptions
        are judged on ``latest`` only, so a corrected misconception stops counting."""
        norm = normalize_text(text)
        misconceptions = self.detector.detect(topic, latest if latest is not None else text)
        penalised = {m.concept_id for m in misconceptions}
        concepts: list[ConceptEvaluation] = []
        correct_claims: list[str] = []
        missing_concepts: list[str] = []

        for concept in topic.concepts:
            covered, missing = [], []
            for point in concept.expected_points:
                hits = count_matches(norm, point.keywords)
                if len(hits) >= point.min_matches:
                    covered.append(point.id)
                    correct_claims.append(point.text)
                else:
                    missing.append(point.id)
            if not covered and concept.id not in penalised:
                missing_concepts.append(concept.id)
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

        incorrect_claims = [m.incorrect_claim or m.evidence for m in misconceptions]
        if misconceptions:
            overall_status = "incorrect"
            confidence = 0.75
        elif not concepts:
            overall_status = "uncertain"
            confidence = 0.35
        elif all(c.completeness >= 0.7 and c.correctness >= 0.7 for c in concepts) and not missing_concepts:
            overall_status = "correct"
            confidence = 0.85
        else:
            overall_status = "incomplete"
            confidence = 0.7

        focus_concept = next((c for c in topic.concepts if c.id == focus_concept_id), topic.concepts[0])
        used = set(delivered_hints or [])
        socratic = next((q for q in focus_concept.socratic_questions if q not in used), None)
        intervention = (
            "ask_socratic_question" if misconceptions or (concepts and overall_status == "incomplete") else "continue_listening"
        )

        return ExplanationEvaluation(
            source="heuristic",
            overall_status=overall_status,
            concepts=concepts,
            misconceptions=misconceptions,
            correct_claims=correct_claims,
            incorrect_claims=incorrect_claims,
            missing_concepts=missing_concepts,
            evidence=[m.evidence for m in misconceptions],
            confidence=confidence,
            suggested_socratic_question=socratic,
            suggested_intervention_type=intervention,
            recommended_next_action="Continue listening and let the learner elaborate."
            if overall_status in ("correct", "uncertain")
            else "Offer a targeted Socratic question if the learner asks for help.",
        )

    async def evaluate(
        self, topic: TopicDetail, context: ConversationContext, focus_concept_id: str | None
    ) -> ExplanationEvaluation:
        return self.evaluate_text(
            topic,
            context.student_text(),
            context.latest_student_text(),
            focus_concept_id=focus_concept_id,
            delivered_hints=context.delivered_hints,
        )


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
        addressed_ids: set[str] = set()
        for item in analysis.concepts:
            concept = concepts_by_id.get(item.concept_id)
            if concept is None:
                continue
            addressed_ids.add(concept.id)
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
                    clarity_score=round(item.clarity_score, 2),
                    relationship_score=round(item.relationship_score, 2),
                    terminology_score=round(item.terminology_score, 2),
                )
            )
        misconceptions = self.detector.validate(
            topic,
            [m.model_dump() for m in analysis.misconceptions],
        )
        missing_concepts = [c.id for c in topic.concepts if c.id not in addressed_ids]
        return ExplanationEvaluation(
            source="gemini",
            overall_status=analysis.overall_status,
            concepts=concepts,
            misconceptions=misconceptions,
            correct_claims=list(analysis.correct_claims),
            incorrect_claims=list(analysis.incorrect_claims),
            missing_concepts=missing_concepts,
            evidence=list(analysis.evidence),
            confidence=round(analysis.confidence, 2),
            suggested_socratic_question=analysis.suggested_socratic_question or None,
            suggested_intervention_type=analysis.suggested_intervention_type,
            recommended_next_action=analysis.recommended_next_action or None,
            feedback=analysis.feedback,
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
                result = await self.primary.evaluate(topic, context, focus_concept_id)
            except AIProviderError as exc:
                logger.info("evaluation_fallback", extra={"reason": str(exc)})
            else:
                grounded = await self.fallback.evaluate(topic, context, focus_concept_id)
                return merge_beyond_focus(topic, result, grounded, focus_concept_id)
        return await self.fallback.evaluate(topic, context, focus_concept_id)


def merge_beyond_focus(
    topic: TopicDetail,
    primary: ExplanationEvaluation,
    grounded: ExplanationEvaluation,
    focus_concept_id: str | None,
) -> ExplanationEvaluation:
    """Add keyword-grounded coverage for concepts other than the focus one.

    One answer can cover several concepts, but the model tends to score only the
    concept in focus. The focus concept keeps the model's judgement; for every
    other concept, points the knowledge base's keywords confirm are added, so
    later ideas the learner already explained are credited reliably.
    """
    by_id = {c.concept_id: c for c in primary.concepts}
    expected = {c.id: [p.id for p in c.expected_points] for c in topic.concepts}
    for extra in grounded.concepts:
        if extra.concept_id == focus_concept_id or not extra.covered_point_ids:
            continue
        current = by_id.get(extra.concept_id)
        if current is None:
            by_id[extra.concept_id] = extra
            continue
        covered = list(dict.fromkeys([*current.covered_point_ids, *extra.covered_point_ids]))
        points = expected[extra.concept_id]
        by_id[extra.concept_id] = current.model_copy(
            update={
                "covered_point_ids": covered,
                "missing_point_ids": [p for p in points if p not in covered],
                "completeness": round(len(covered) / len(points), 2),
            }
        )
    concepts = [by_id[c.id] for c in topic.concepts if c.id in by_id]
    missing = [c.id for c in topic.concepts if c.id not in by_id]
    return primary.model_copy(update={"concepts": concepts, "missing_concepts": missing})
