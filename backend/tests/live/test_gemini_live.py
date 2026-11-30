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
