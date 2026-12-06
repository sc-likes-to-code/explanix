"""Live Gemini integration test — real network call, real API key.

Skipped (and reported as skipped) unless GEMINI_API_KEY is set:

    GEMINI_API_KEY=... pytest -m live
"""

import os

import pytest

from app.ai.context import ConversationContext
from app.ai.provider import GeminiProvider
from app.ai.reasoning_service import ReasoningService
from app.engines.evaluation.evaluation_engine import AIEvaluator
from app.schemas.enums import MessageRole
from app.services.topic_service import TopicService

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not os.getenv("GEMINI_API_KEY"), reason="GEMINI_API_KEY not set — live Gemini test not run"),
]


async def test_gemini_explanation_analysis_live():
    provider = GeminiProvider(os.environ["GEMINI_API_KEY"], os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"))
    topic = TopicService.from_directory().get("biology-photosynthesis")
    ctx = ConversationContext()
    ctx.add(
        MessageRole.STUDENT, "Plants take carbon dioxide and water and use sunlight to make glucose. They get food from the soil."
    )
    result = await AIEvaluator(ReasoningService(provider)).evaluate(topic, ctx, "photo-overview")
    assert result.source == "gemini"
    assert any(c.concept_id == "photo-overview" for c in result.concepts)


async def test_gemini_scores_concepts_beyond_the_focus_live():
    """One answer that covers later concepts must be credited for them too."""
    provider = GeminiProvider(os.environ["GEMINI_API_KEY"], os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"))
    topic = TopicService.from_directory().get("cs-binary-search")
    ctx = ConversationContext()
    ctx.add(
        MessageRole.STUDENT,
        "The list must be sorted so we can discard half. We look at the middle element, compare it with the target, "
        "go left or right, and repeat until found or the range is empty. That makes it O(log n), unlike linear search.",
    )
    result = await AIEvaluator(ReasoningService(provider)).evaluate(topic, ctx, "bs-precondition")
    scored = {c.concept_id for c in result.concepts if c.covered_point_ids}
    assert {"bs-precondition", "bs-halving", "bs-complexity"} <= scored
