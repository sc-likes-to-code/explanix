"""GeminiProvider structure, exercised offline.

These tests construct the real ``GeminiProvider`` (real ``google-genai`` client,
dummy key, no network) and replace only the final SDK call. They prove the
request configuration, parsing and error mapping. They do NOT prove that
Gemini answers well, or at all — that needs a real key (tests/live).
"""

from types import SimpleNamespace

import pytest

from app.ai.context import ConversationContext
from app.ai.provider import AIProviderError, GeminiProvider
from app.ai.reasoning_service import ReasoningService
from app.ai.schemas import ExplanationAnalysis, ScaffoldMessage
from app.core.config import AIProvider, Settings
from app.engines.evaluation.evaluation_engine import AIEvaluator, EvaluationEngine
from app.schemas.enums import MessageRole
from app.services.topic_service import TopicService


def provider_with(fake_generate) -> GeminiProvider:
    provider = GeminiProvider(api_key="offline-test-key", model="gemini-test", timeout_seconds=1)
    provider._client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=fake_generate)))
    return provider


async def test_requests_json_with_schema_and_system_prompt():
    seen = {}

    async def fake(*, model, contents, config):
        seen.update(model=model, contents=contents, config=config)
        return SimpleNamespace(parsed=None, text='{"message": "What do plants need?", "recommended_level": 1}')

    result = await provider_with(fake).generate_structured(system="SYS", prompt="PROMPT", schema=ScaffoldMessage)
    assert result == ScaffoldMessage(message="What do plants need?", recommended_level=1)
    assert seen["model"] == "gemini-test" and seen["contents"] == "PROMPT"
    assert seen["config"].response_mime_type == "application/json"
    assert seen["config"].response_schema is ScaffoldMessage
    assert seen["config"].system_instruction == "SYS"


async def test_uses_sdk_parsed_object_when_present():
    parsed = ScaffoldMessage(message="Hint", recommended_level=2)

    async def fake(**_):
        return SimpleNamespace(parsed=parsed, text="ignored")

    assert await provider_with(fake).generate_structured(system="", prompt="", schema=ScaffoldMessage) is parsed


async def test_tolerates_code_fences():
    async def fake(**_):
        return SimpleNamespace(parsed=None, text='```json\n{"message": "Hi", "recommended_level": 1}\n```')

    assert (await provider_with(fake).generate_structured(system="", prompt="", schema=ScaffoldMessage)).message == "Hi"


@pytest.mark.parametrize(
    "text",
    ["not json at all", '{"message": "x"}', '{"message": "x", "recommended_level": 9}', ""],
)
async def test_schema_mismatch_becomes_provider_error(text):
    async def fake(**_):
        return SimpleNamespace(parsed=None, text=text)

    with pytest.raises(AIProviderError):
        await provider_with(fake).generate_structured(system="", prompt="", schema=ScaffoldMessage)


@pytest.mark.parametrize("exc", [ConnectionError("offline"), OSError("dns"), RuntimeError("sdk bug")])
async def test_any_client_failure_becomes_provider_error(exc):
    async def fake(**_):
        raise exc

    with pytest.raises(AIProviderError):
        await provider_with(fake).generate_structured(system="", prompt="", schema=ScaffoldMessage)


async def test_sdk_api_error_becomes_provider_error():
    from google.genai import errors

    async def fake(**_):
        raise errors.APIError(429, {"error": {"code": 429, "message": "rate limited", "status": "RESOURCE_EXHAUSTED"}})

    with pytest.raises(AIProviderError, match="429"):
        await provider_with(fake).generate_structured(system="", prompt="", schema=ScaffoldMessage)


async def test_timeout_becomes_provider_error():
    import asyncio

    async def fake(**_):
        await asyncio.sleep(5)

    with pytest.raises(AIProviderError, match="timed out"):
        await provider_with(fake).generate_structured(system="", prompt="", schema=ScaffoldMessage)


async def test_evaluation_falls_back_to_heuristic_when_gemini_fails():
    """A Gemini outage must never break a learner's turn."""

    async def fake(**_):
        raise ConnectionError("offline")

    topic = TopicService.from_directory().get("biology-photosynthesis")
    ctx = ConversationContext()
    ctx.add(MessageRole.STUDENT, "Plants use sunlight, water and carbon dioxide to make glucose.")
    engine = EvaluationEngine(primary=AIEvaluator(ReasoningService(provider_with(fake))))
    result = await engine.evaluate(topic, ctx, None)
    assert result.source == "heuristic"


async def test_gemini_output_with_unknown_ids_is_discarded():
    """The model cannot introduce concepts, points or misconceptions outside the knowledge base."""

    async def fake(**_):
        analysis = ExplanationAnalysis(
            concepts=[
                {
                    "concept_id": "photo-overview",
                    "covered_point_ids": ["made-up-point"],
                    "missing_point_ids": [],
                    "correctness": 1,
                },
                {"concept_id": "not-a-concept", "covered_point_ids": [], "missing_point_ids": [], "correctness": 1},
            ],
            misconceptions=[{"misconception_id": "invented", "evidence": "x"}],
            feedback="ok",
        )
        return SimpleNamespace(parsed=analysis, text="")

    topic = TopicService.from_directory().get("biology-photosynthesis")
    ctx = ConversationContext()
    ctx.add(MessageRole.STUDENT, "Plants make food.")
    result = await AIEvaluator(ReasoningService(provider_with(fake))).evaluate(topic, ctx, None)
    assert [c.concept_id for c in result.concepts] == ["photo-overview"]
    assert result.concepts[0].covered_point_ids == []
    assert result.misconceptions == []


def test_provider_selection_from_settings():
    assert Settings(_env_file=None, gemini_api_key=None).ai_provider == AIProvider.MOCK
    assert Settings(_env_file=None, gemini_api_key="k").ai_provider == AIProvider.GEMINI
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        Settings(_env_file=None, ai_provider="gemini", gemini_api_key=None)


async def test_scaffold_level_is_decided_by_caie_not_gemini():
    """Gemini may word the scaffold, but its recommended_level never changes the level CAIE chose."""
    from app.engines.scaffolding.scaffolding_engine import ScaffoldingEngine
    from app.schemas.enums import AssistanceLevel

    async def fake(**_):
        return SimpleNamespace(parsed=ScaffoldMessage(message="Think about light.", recommended_level=4), text="")

    concept = TopicService.from_directory().get("biology-photosynthesis").concepts[0]
    engine = ScaffoldingEngine(ReasoningService(provider_with(fake)))
    scaffold = await engine.generate(concept, AssistanceLevel.HINT, None, ConversationContext())
    assert scaffold.level == AssistanceLevel.HINT and scaffold.source == "gemini"


async def test_scaffold_falls_back_to_knowledge_base_when_gemini_fails():
    from app.engines.scaffolding.scaffolding_engine import ScaffoldingEngine
    from app.schemas.enums import AssistanceLevel

    async def fake(**_):
        raise ConnectionError("offline")

    concept = TopicService.from_directory().get("biology-photosynthesis").concepts[0]
    engine = ScaffoldingEngine(ReasoningService(provider_with(fake)))
    scaffold = await engine.generate(concept, AssistanceLevel.SOCRATIC_QUESTION, None, ConversationContext())
    assert scaffold.source == "knowledge_base" and scaffold.message
