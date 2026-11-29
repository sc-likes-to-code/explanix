"""Educational reasoning operations backed by an ``LLMProvider``.

Each method returns a validated schema or raises ``AIProviderError``. Engines
catch that error and fall back to their deterministic implementations, so the
product keeps working (with reduced nuance) without an AI provider.
"""

from __future__ import annotations

import time

from app.ai.context import ConversationContext
from app.ai.prompts import (
    EXPLANATION_ANALYSIS,
    LEVEL_INSTRUCTIONS,
    RECALL_CONTEXT,
    SCAFFOLD,
    SYSTEM_TUTOR,
    TEACH_BACK,
    PromptTemplate,
    concept_reference,
    topic_reference,
)
from app.ai.provider import LLMProvider
from app.ai.schemas import ExplanationAnalysis, RecallContextAnalysis, ScaffoldMessage, TeachBackEvaluation
from app.core.logging import get_logger
from app.schemas.enums import AssistanceLevel
from app.schemas.topics import Concept, TopicDetail

logger = get_logger(__name__)


class ReasoningService:
    def __init__(self, provider: LLMProvider) -> None:
        self.provider = provider

    @property
    def available(self) -> bool:
        return self.provider.name != "mock" or bool(getattr(self.provider, "handlers", None))

    async def _call(self, template: PromptTemplate, schema, **values: str):
        prompt = template.render(**values)
        started = time.perf_counter()
        try:
            return await self.provider.generate_structured(system=SYSTEM_TUTOR, prompt=prompt, schema=schema)
        finally:
            logger.info(
                "ai_call",
                extra={
                    "prompt": template.name,
                    "prompt_version": template.version,
                    "provider": self.provider.name,
                    "ms": round((time.perf_counter() - started) * 1000),
                },
            )

    async def analyze_explanation(
        self, topic: TopicDetail, context: ConversationContext, focus_concept_id: str | None
    ) -> ExplanationAnalysis:
        previous_hints = "; ".join(context.delivered_hints) if context.delivered_hints else "none"
        return await self._call(
            EXPLANATION_ANALYSIS,
            ExplanationAnalysis,
            language=context.language,
            reference=topic_reference(topic),
            focus=focus_concept_id or "none",
            previous_hints=previous_hints,
            transcript=context.render(),
        )

    async def analyze_recall_context(self, topic: TopicDetail, context: ConversationContext) -> RecallContextAnalysis:
        return await self._call(
            RECALL_CONTEXT, RecallContextAnalysis, reference=topic_reference(topic), transcript=context.render()
        )

    async def generate_scaffold(
        self, concept: Concept, level: AssistanceLevel, missing_point: str, context: ConversationContext
    ) -> ScaffoldMessage:
        """Recall clue, contextual hint, direct answer, or explanation, depending on ``level``."""
        previous_hints = "; ".join(context.delivered_hints) if context.delivered_hints else "none"
        return await self._call(
            SCAFFOLD,
            ScaffoldMessage,
            language=context.language,
            concept_name=concept.name,
            level=str(level.value),
            level_instruction=LEVEL_INSTRUCTIONS[level],
            missing_point=missing_point,
            previous_hints=previous_hints,
            concept_reference=concept_reference(concept),
            transcript=context.render(),
        )

    async def evaluate_teach_back(self, concept: Concept, teach_back: str, *, language: str = "en-US") -> TeachBackEvaluation:
        return await self._call(
            TEACH_BACK,
            TeachBackEvaluation,
            language=language,
            concept_name=concept.name,
            concept_reference=concept_reference(concept),
            transcript=teach_back,
        )
