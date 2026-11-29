"""Progressive Scaffolding Engine (Five-Level Model).

Produces the learner-facing message for an authorised assistance level:

    1 Recall clue (Socratic question) -> 2 Contextual hint -> 3 Direct answer -> 4 Explanation
    (+ Level 5: Teach-back, prompted and evaluated via ReasoningService.evaluate_teach_back)

The level is decided by the CAIE policy, never by the model. When Gemini is
available it phrases the message; the curated knowledge base is the fallback.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.ai.context import ConversationContext
from app.ai.provider import AIProviderError
from app.ai.reasoning_service import ReasoningService
from app.core.logging import get_logger
from app.schemas.enums import AssistanceLevel
from app.schemas.topics import Concept

logger = get_logger(__name__)

TEACH_BACK_PROMPT = "Now, in your own words, can you explain that back to me as if I were learning it for the first time?"


@dataclass(frozen=True, slots=True)
class Scaffold:
    level: AssistanceLevel
    message: str
    source: str  # "gemini" | "knowledge_base"


class ScaffoldingEngine:
    def __init__(self, reasoning: ReasoningService | None = None) -> None:
        self.reasoning = reasoning

    @staticmethod
    def from_knowledge_base(
        concept: Concept,
        level: AssistanceLevel,
        missing_point: str | None,
        attempt: int = 0,
        *,
        delivered_hints: list[str] | None = None,
    ) -> str:
        used = set(delivered_hints or [])
        if level == AssistanceLevel.SOCRATIC_QUESTION:
            if concept.socratic_questions:
                unused = [q for q in concept.socratic_questions if q not in used]
                pool = unused or concept.socratic_questions
                return pool[attempt % len(pool)]
            return f"What do you already know about {concept.name.lower()}? Start from there?"
        if level == AssistanceLevel.HINT:
            if concept.hints:
                unused = [h for h in concept.hints if h not in used]
                pool = unused or concept.hints
                return pool[attempt % len(pool)]
            return f"Think about this: {missing_point or concept.essential_facts[0]}"
        if level == AssistanceLevel.PARTIAL_EXPLANATION:
            fact = missing_point or concept.essential_facts[0]
            return f"The key point here is: {fact} How does that connect to the rest of your explanation?"
        facts = " ".join(concept.essential_facts[:2])
        return f"{concept.definition} {facts}".strip()

    async def generate(
        self,
        concept: Concept,
        level: AssistanceLevel,
        missing_point: str | None,
        context: ConversationContext,
        attempt: int = 0,
    ) -> Scaffold:
        if self.reasoning is not None and self.reasoning.available:
            try:
                result = await self.reasoning.generate_scaffold(
                    concept, level, missing_point or concept.essential_facts[0], context
                )
                msg = result.message.strip()
                if msg:
                    context.record_hint(msg)
                    return Scaffold(level=level, message=msg, source="gemini")
            except AIProviderError as exc:
                logger.info("scaffold_fallback", extra={"reason": str(exc)})
        kb_msg = self.from_knowledge_base(concept, level, missing_point, attempt, delivered_hints=context.delivered_hints)
        context.record_hint(kb_msg)
        return Scaffold(level=level, message=kb_msg, source="knowledge_base")
