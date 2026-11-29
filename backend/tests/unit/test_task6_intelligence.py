"""Task 6 tests: Gemini educational reasoning, misconception intelligence, 5-level scaffolding,
teach-back evaluation, CAIE consent boundaries, and cross-session isolation.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.ai.context import ConversationContext
from app.ai.provider import AIProviderError, GeminiProvider, MockProvider
from app.ai.reasoning_service import ReasoningService
from app.ai.schemas import (
    ConceptAnalysis,
    ExplanationAnalysis,
    RecallContextAnalysis,
    ScaffoldMessage,
    TeachBackEvaluation,
)
from app.core.config import Settings
from app.core.container import build_container
from app.core.security import CurrentUser
from app.database.memory_repository import InMemoryRepository
from app.engines.evaluation.evaluation_engine import AIEvaluator, HeuristicEvaluator
from app.engines.mastery.mastery_engine import ConceptMasteryInput, MasteryEngine
from app.engines.misconception.misconception_engine import MisconceptionDetector
from app.engines.scaffolding.scaffolding_engine import ScaffoldingEngine
from app.schemas.enums import AssistanceLevel, ConceptOutcome, InterventionState, MessageRole
from app.schemas.learning import SpeechSubmission
from app.schemas.preferences import LearningPace, LearningTimingSettings
from app.services.topic_service import TopicService


@pytest.fixture(scope="module")
def topics() -> TopicService:
    return TopicService.from_directory()


def _ctx(text: str, *, session_id: str = "s1", user_id: str = "u1", language: str = "en-US") -> ConversationContext:
    c = ConversationContext(session_id=session_id, user_id=user_id, language=language)
    c.add(MessageRole.STUDENT, text)
    return c


async def test_correct_and_incomplete_and_uncertain_evaluations(topics):
    photo = topics.get("biology-photosynthesis")
    heuristic = HeuristicEvaluator()

    # Complete concept
    complete = heuristic.evaluate_text(
        photo,
        "Plants take in carbon dioxide and water, use sunlight to make glucose, and release oxygen.",
    )
    assert complete.overall_status == "incomplete"  # other concepts still missing
    assert "photo-chloroplast" in complete.missing_concepts

    # Uncertain when insufficient evidence
    uncertain = heuristic.evaluate_text(photo, "Um, I'm not sure yet.")
    assert uncertain.overall_status == "uncertain"
    assert uncertain.confidence < 0.5


async def test_informal_correct_explanation_via_gemini_not_penalized(topics):
    newton = topics.get("physics-newtons-laws")
    provider = MockProvider(
        {
            ExplanationAnalysis: lambda _s, _p: ExplanationAnalysis(
                overall_status="incomplete",
                concepts=[
                    ConceptAnalysis(
                        concept_id="newton-first",
                        covered_point_ids=["n1-rest", "n1-motion"],
                        missing_point_ids=["n1-inertia"],
                        correctness=0.95,
                        clarity_score=0.9,
                        relationship_score=0.85,
                        terminology_score=0.6,
                    )
                ],
                misconceptions=[],
                correct_claims=["Objects keep doing what they're doing unless pushed or pulled."],
                confidence=0.9,
                suggested_socratic_question="What name do physicists give to this tendency to resist changes in motion?",
                suggested_intervention_type="ask_socratic_question",
                feedback="Great intuition — you described the core idea clearly.",
            )
        }
    )
    res = await AIEvaluator(ReasoningService(provider)).evaluate(
        newton,
        _ctx("Stuff sitting still stays still and moving stuff keeps moving unless a push stops it."),
        "newton-first",
    )
    assert res.source == "gemini"
    assert res.misconceptions == []
    assert res.concepts[0].correctness >= 0.9
    assert res.suggested_socratic_question is not None


async def test_multiple_misconceptions_and_deduplication(topics):
    photo = topics.get("biology-photosynthesis")
    detector = MisconceptionDetector()
    proposed = [
        {"misconception_id": "m-food-from-soil", "evidence": "food from the soil", "severity": "high"},
        {"misconception_id": "m-food-from-soil", "evidence": "duplicate entry", "severity": "low"},
        {"misconception_id": "m-oxygen-from-co2", "evidence": "oxygen from co2", "severity": "medium"},
        {"misconception_id": "invented-id", "evidence": "ignored"},
    ]
    validated = detector.validate(photo, proposed)
    assert [m.misconception_id for m in validated] == ["m-food-from-soil", "m-oxygen-from-co2"]
    assert validated[0].correct_understanding


async def test_five_level_scaffolding_and_non_repetition(topics):
    concept = topics.get("biology-photosynthesis").concepts[0]
    ctx = _ctx("Plants use water.")
    engine = ScaffoldingEngine(ReasoningService(MockProvider()))

    s1 = await engine.generate(concept, AssistanceLevel.SOCRATIC_QUESTION, None, ctx, attempt=0)
    s2 = await engine.generate(concept, AssistanceLevel.SOCRATIC_QUESTION, None, ctx, attempt=0)
    assert s1.message != s2.message  # avoids repeating the same question
    assert s1.source == "knowledge_base"

    s3 = await engine.generate(concept, AssistanceLevel.PARTIAL_EXPLANATION, "Carbon dioxide is taken in", ctx)
    assert "Carbon dioxide is taken in" in s3.message

    s4 = await engine.generate(concept, AssistanceLevel.FULL_EXPLANATION, None, ctx)
    assert concept.definition in s4.message


async def test_teach_back_evaluation_and_assisted_classification_via_orchestrator():
    settings = Settings(_env_file=None, environment="test", auth_mode="development")
    provider = MockProvider(
        {
            ExplanationAnalysis: lambda _s, _p: ExplanationAnalysis(
                overall_status="incomplete",
                concepts=[
                    ConceptAnalysis(
                        concept_id="photo-overview",
                        covered_point_ids=["p-co2", "p-water"],
                        missing_point_ids=["p-light", "p-glucose", "p-oxygen"],
                        correctness=0.8,
                    )
                ],
                misconceptions=[],
                suggested_intervention_type="recommend_contextual_hint",
                feedback="Good start.",
            ),
            ScaffoldMessage: lambda _s, _p: ScaffoldMessage(
                message="Light energy from the sun drives the reaction.", recommended_level=4
            ),
            TeachBackEvaluation: lambda _s, _p: TeachBackEvaluation(
                understood=True,
                genuine_understanding=True,
                correctness=0.95,
                completeness=0.9,
                correct_parts=["Sun's light energy powers conversion of CO2 and water into glucose."],
                remaining_misconceptions=[],
                missing_relationships=[],
                needs_further_assistance=False,
                recommended_next_action="Advance to next concept",
                feedback="Clear explanation in your own words!",
            ),
        }
    )
    container = build_container(settings, repo=InMemoryRepository(), provider=provider)
    user = CurrentUser(id="learner-1", email="l@example.com", display_name="L", is_development_user=True)
    timing = LearningTimingSettings(learning_pace=LearningPace.QUICK, thinking_interval_seconds=15, permission_request_limit=2)
    session = await container.orchestrator.create_session(user, "biology-photosynthesis", timing)

    # Learner asks explicitly for help -> enters ASSISTING -> delivers scaffold -> enters TEACH_BACK
    help_res = await container.orchestrator.submit_speech(
        user, session.id, SpeechSubmission(text="help me with this", is_final=True, language="hi-IN")
    )
    assert help_res.session.state == InterventionState.TEACH_BACK

    # Learner completes teach-back -> evaluated by TeachBackEvaluation, recorded as assisted (NOT independent)
    tb_res = await container.orchestrator.submit_speech(
        user,
        session.id,
        SpeechSubmission(
            text="Sunlight gives the energy to turn carbon dioxide and water into glucose and oxygen.",
            is_final=True,
            language="hi-IN",
        ),
    )
    eval_events = [e for e in tb_res.events if e.type.value == "EVALUATION_UPDATED"]
    assert eval_events and "teach_back" in eval_events[-1].payload
    assert eval_events[-1].payload["teach_back"]["genuine_understanding"] is True

    await container.orchestrator.complete(user, session.id)
    report = await container.reports.build(user, session.id, persist_mastery=True)
    overview_report = next(c for c in report.concepts if c.concept_id == "photo-overview")
    assert overview_report.outcome != ConceptOutcome.INDEPENDENT
    assert report.extra["learning_metrics"]["independent_recall"] == 0


async def test_gemini_retries_transient_429_and_respects_caie_boundaries():
    from google.genai import errors

    calls = 0

    async def flaky(**_):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise errors.APIError(429, {"error": {"code": 429, "message": "rate limited"}})
        return SimpleNamespace(
            parsed=ScaffoldMessage(message="Think about sunlight.", recommended_level=4),
            text="",
        )

    provider = GeminiProvider(api_key="dummy", model="gemini-2.5-flash", timeout_seconds=2, max_retries=1)
    provider._client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=flaky)))
    res = await provider.generate_structured(system="S", prompt="P", schema=ScaffoldMessage)
    assert calls == 2 and res.message == "Think about sunlight."

    # CAIE boundary: even if Gemini recommends intervention, silence/EVALUATION_UPDATED never triggers assistance
    settings = Settings(_env_file=None, environment="test", auth_mode="development")
    ai_provider = MockProvider(
        {
            ExplanationAnalysis: lambda _s, _p: ExplanationAnalysis(
                overall_status="incomplete",
                concepts=[
                    ConceptAnalysis(
                        concept_id="bs-halving",
                        covered_point_ids=[],
                        missing_point_ids=["h-middle"],
                        correctness=0.5,
                    )
                ],
                suggested_intervention_type="recommend_direct_explanation",
                feedback="Keep going.",
            )
        }
    )
    container = build_container(settings, repo=InMemoryRepository(), provider=ai_provider)
    user = CurrentUser(id="learner-2", email="l2@example.com", display_name="L2", is_development_user=True)
    s = await container.orchestrator.create_session(
        user,
        "cs-binary-search",
        LearningTimingSettings(learning_pace=LearningPace.QUICK, thinking_interval_seconds=15, permission_request_limit=1),
    )
    res_speech = await container.orchestrator.submit_speech(user, s.id, SpeechSubmission(text="Binary search searches a list"))
    assert res_speech.session.state == InterventionState.LISTENING
    assert not any(e.type.value == "INTERVENTION_STARTED" for e in res_speech.events)


async def test_cross_session_context_isolation():
    settings = Settings(_env_file=None, environment="test", auth_mode="development")
    container = build_container(settings, repo=InMemoryRepository(), provider=MockProvider())
    u1 = CurrentUser(id="user-a", email="a@example.com", display_name="A", is_development_user=False)
    u2 = CurrentUser(id="user-b", email="b@example.com", display_name="B", is_development_user=False)
    timing = LearningTimingSettings(learning_pace=LearningPace.QUICK, thinking_interval_seconds=15, permission_request_limit=2)

    s1 = await container.orchestrator.create_session(u1, "biology-photosynthesis", timing)
    s2 = await container.orchestrator.create_session(u2, "biology-photosynthesis", timing)

    await container.orchestrator.submit_speech(u1, s1.id, SpeechSubmission(text="Secret user A explanation about chlorophyll"))
    rt1 = await container.orchestrator.runtime_for(u1, s1.id)
    rt2 = await container.orchestrator.runtime_for(u2, s2.id)

    assert "Secret user A" in rt1.context.render()
    assert "Secret user A" not in rt2.context.render()


async def test_recall_context_analysis_schema_and_fallback(topics):
    provider = MockProvider(
        {
            RecallContextAnalysis: lambda _s, _p: RecallContextAnalysis(
                likely_struggling_with_concept_id="photo-calvin",
                missing_point_id="k-stroma",
                is_recall_difficulty=True,
                recommended_action="consider_permission_request",
                confidence=0.85,
                rationale="Learner paused before naming where the Calvin cycle occurs.",
            )
        }
    )
    res = await ReasoningService(provider).analyze_recall_context(
        topics.get("biology-photosynthesis"), _ctx("The Calvin cycle happens in the...")
    )
    assert res.is_recall_difficulty is True
    assert res.recommended_action == "consider_permission_request"

    # Missing handler falls back cleanly via AIProviderError
    with pytest.raises(AIProviderError):
        await ReasoningService(MockProvider()).analyze_recall_context(topics.get("biology-photosynthesis"), _ctx("..."))


def test_mastery_classifies_self_correction_and_direct_answer_separately():
    engine = MasteryEngine()
    self_corr = engine.classify(
        ConceptMasteryInput(
            "c",
            completeness=0.8,
            correctness=0.9,
            addressed=True,
            misconceptions_detected=1,
            misconceptions_self_corrected=1,
        )
    )
    direct_ans = engine.classify(
        ConceptMasteryInput(
            "c",
            completeness=0.8,
            correctness=0.9,
            addressed=True,
            assistance_levels=[AssistanceLevel.PARTIAL_EXPLANATION],
        )
    )
    assert self_corr == ConceptOutcome.SELF_CORRECTED
    assert direct_ans == ConceptOutcome.EXPLANATION_ASSISTED
