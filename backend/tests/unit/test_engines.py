"""Evaluation, misconception, scaffolding, mastery, policy and AI-layer tests."""

import pytest

from app.ai.context import ConversationContext
from app.ai.parser import extract_json
from app.ai.provider import AIProviderError, MockProvider
from app.ai.reasoning_service import ReasoningService
from app.ai.schemas import ConceptAnalysis, ExplanationAnalysis, MisconceptionFinding, ScaffoldMessage
from app.engines.evaluation.evaluation_engine import AIEvaluator, EvaluationEngine, HeuristicEvaluator
from app.engines.intervention.intervention_policy import InterventionPolicy
from app.engines.intervention.recall_detector import RecallDetector
from app.engines.mastery.mastery_engine import ConceptMasteryInput, MasteryEngine
from app.engines.scaffolding.scaffolding_engine import ScaffoldingEngine
from app.schemas.enums import AssistanceLevel, ConceptOutcome, ConsentDecision, MessageRole, RecallSignalKind
from app.services.topic_service import TopicService


@pytest.fixture(scope="module")
def topics() -> TopicService:
    return TopicService.from_directory()


def ctx(text: str) -> ConversationContext:
    c = ConversationContext()
    c.add(MessageRole.STUDENT, text)
    return c


def test_knowledge_base_loads_three_topics(topics):
    ids = {t.id for t in topics.list()}
    assert ids == {"biology-photosynthesis", "physics-newtons-laws", "cs-binary-search"}
    for summary in topics.list():
        assert summary.concept_count == len(topics.get(summary.id).concepts) >= 3


def test_heuristic_evaluation_scores_coverage(topics):
    topic = topics.get("biology-photosynthesis")
    result = HeuristicEvaluator().evaluate_text(
        topic, "Plants take in carbon dioxide and water and use sunlight to make glucose, releasing oxygen."
    )
    overview = next(c for c in result.concepts if c.concept_id == "photo-overview")
    assert overview.completeness == 1.0
    assert overview.correctness == 1.0
    assert result.source == "heuristic"


def test_heuristic_detects_misconception(topics):
    topic = topics.get("biology-photosynthesis")
    result = HeuristicEvaluator().evaluate_text(topic, "Plants get their food from the soil and make oxygen from carbon dioxide.")
    found = {m.misconception_id for m in result.misconceptions}
    assert {"m-food-from-soil", "m-oxygen-from-co2"} <= found
    overview = next(c for c in result.concepts if c.concept_id == "photo-overview")
    assert overview.correctness < 1.0


async def test_ai_evaluator_discards_unknown_ids(topics):
    topic = topics.get("cs-binary-search")
    provider = MockProvider(
        {
            ExplanationAnalysis: lambda s, p: ExplanationAnalysis(
                concepts=[
                    ConceptAnalysis(
                        concept_id="bs-halving", covered_point_ids=["h-middle", "invented"], missing_point_ids=[], correctness=0.9
                    ),
                    ConceptAnalysis(concept_id="not-a-concept", covered_point_ids=[], missing_point_ids=[], correctness=1),
                ],
                misconceptions=[
                    MisconceptionFinding(misconception_id="m-works-unsorted", evidence="any list"),
                    MisconceptionFinding(misconception_id="made-up", evidence="x"),
                ],
                feedback="Nice start.",
            )
        }
    )
    result = await AIEvaluator(ReasoningService(provider)).evaluate(topic, ctx("look at the middle"), "bs-halving")
    assert [c.concept_id for c in result.concepts] == ["bs-halving"]
    assert result.concepts[0].covered_point_ids == ["h-middle"]
    assert [m.misconception_id for m in result.misconceptions] == ["m-works-unsorted"]
    assert result.source == "gemini"


async def test_evaluation_engine_falls_back_when_ai_fails(topics):
    engine = EvaluationEngine(primary=AIEvaluator(ReasoningService(MockProvider())))  # no handler -> error
    result = await engine.evaluate(topics.get("cs-binary-search"), ctx("the list must be sorted"), None)
    assert result.source == "heuristic"


async def test_scaffolding_uses_knowledge_base_without_ai(topics):
    concept = topics.get("physics-newtons-laws").concepts[0]
    engine = ScaffoldingEngine(ReasoningService(MockProvider()))
    for level in AssistanceLevel:
        scaffold = await engine.generate(concept, level, None, ctx(""))
        assert scaffold.source == "knowledge_base" and scaffold.message
    q = await engine.generate(concept, AssistanceLevel.SOCRATIC_QUESTION, None, ctx(""))
    assert q.message.endswith("?")


async def test_scaffolding_uses_ai_when_available(topics):
    concept = topics.get("physics-newtons-laws").concepts[0]
    provider = MockProvider({ScaffoldMessage: lambda s, p: {"message": "What keeps a puck sliding?", "recommended_level": 4}})
    scaffold = await ScaffoldingEngine(ReasoningService(provider)).generate(
        concept, AssistanceLevel.SOCRATIC_QUESTION, None, ctx("")
    )
    # The level stays what the CAIE authorised, whatever the model recommends.
    assert scaffold.level == AssistanceLevel.SOCRATIC_QUESTION
    assert scaffold.source == "gemini"
    assert "ASSISTANCE LEVEL 1" in provider.calls[0][0]


def test_policy_clamps_ai_recommendation():
    assert (
        InterventionPolicy.authorize_ai_recommendation(
            recommended=AssistanceLevel.FULL_EXPLANATION, authorized=AssistanceLevel.HINT
        )
        == AssistanceLevel.HINT
    )
    assert InterventionPolicy.authorize_ai_recommendation(recommended=AssistanceLevel.HINT, authorized=None) is None


def test_policy_level_progression():
    nxt = InterventionPolicy.next_level
    assert nxt(None, ConsentDecision.YES) == AssistanceLevel.SOCRATIC_QUESTION
    assert nxt(AssistanceLevel.HINT, ConsentDecision.HELP_ME) == AssistanceLevel.PARTIAL_EXPLANATION
    assert nxt(AssistanceLevel.FULL_EXPLANATION, ConsentDecision.YES) == AssistanceLevel.FULL_EXPLANATION
    assert nxt(None, ConsentDecision.EXPLICIT_ANSWER_REQUEST) == AssistanceLevel.FULL_EXPLANATION


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("so the light goes into the, um", RecallSignalKind.HESITATION),
        ("I can't remember what it's called", RecallSignalKind.EXPLICIT_FORGETTING),
        ("can you help me", RecallSignalKind.HELP_REQUEST),
        ("just tell me the answer", RecallSignalKind.ANSWER_REQUEST),
    ],
)
def test_recall_detector(text, kind):
    signal = RecallDetector().analyze_transcript(text)
    assert signal is not None and signal.kind == kind


def test_recall_detector_ignores_fluent_speech():
    assert RecallDetector().analyze_transcript("Binary search halves a sorted list each step.") is None
    assert RecallDetector().analyze_silence(0.0).kind == RecallSignalKind.SILENCE
    assert RecallDetector().analyze_silence(6.0).kind == RecallSignalKind.SILENCE
    assert RecallDetector(silence_threshold_seconds=4.0).analyze_silence(2.0) is None


@pytest.mark.parametrize(
    ("item", "expected"),
    [
        (ConceptMasteryInput("c", completeness=0.9, addressed=True), ConceptOutcome.INDEPENDENT),
        (
            ConceptMasteryInput("c", completeness=0.8, addressed=True, assistance_levels=[AssistanceLevel.HINT]),
            ConceptOutcome.HINT_ASSISTED,
        ),
        (
            ConceptMasteryInput("c", completeness=0.6, addressed=True, assistance_levels=[AssistanceLevel.FULL_EXPLANATION]),
            ConceptOutcome.EXPLANATION_ASSISTED,
        ),
        (
            ConceptMasteryInput(
                "c", completeness=0.9, addressed=True, misconceptions_detected=1, misconceptions_self_corrected=1
            ),
            ConceptOutcome.SELF_CORRECTED,
        ),
        (ConceptMasteryInput("c", completeness=0.9, addressed=True, misconceptions_open=1), ConceptOutcome.NEEDS_REVISION),
        (ConceptMasteryInput("c", completeness=0.3, addressed=True), ConceptOutcome.NEEDS_REVISION),
        (ConceptMasteryInput("c", skipped=True), ConceptOutcome.NEEDS_REVISION),
        (ConceptMasteryInput("c"), ConceptOutcome.NOT_COVERED),
    ],
)
def test_mastery_classification(item, expected):
    assert MasteryEngine().classify(item) == expected


def test_parser_tolerates_fences_and_prose():
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Here you go: {"a": [1, 2]} thanks') == {"a": [1, 2]}
    with pytest.raises(ValueError):
        extract_json("no json here")


async def test_mock_provider_without_handler_raises():
    with pytest.raises(AIProviderError):
        await MockProvider().generate_structured(system="", prompt="", schema=ScaffoldMessage)


def test_context_window_is_bounded():
    c = ConversationContext(max_messages=3)
    for i in range(10):
        c.add(MessageRole.STUDENT, f"m{i}")
    assert len(c) == 3 and "m9" in c.render() and "m0" not in c.render()


async def test_ai_evaluation_credits_concepts_beyond_the_focus(topics):
    """If the model scores only the focus concept, later concepts the learner
    already explained are still credited from the knowledge base's keywords."""
    from app.schemas.learning import ConceptEvaluation, ExplanationEvaluation

    topic = topics.get("cs-binary-search")

    class FocusOnly:
        async def evaluate(self, topic, context, focus_concept_id):
            return ExplanationEvaluation(
                source="gemini",
                overall_status="incomplete",
                concepts=[
                    ConceptEvaluation(
                        concept_id="bs-precondition",
                        covered_point_ids=["b-sorted", "b-why-sorted"],
                        correctness=1.0,
                        completeness=1.0,
                    )
                ],
                confidence=0.8,
            )

    ctx = ConversationContext()
    ctx.add(
        MessageRole.STUDENT,
        "It must be sorted so we can discard half. Look at the middle element, compare it with the target, "
        "repeat on the remaining half and stop when found or the range is empty.",
    )
    result = await EvaluationEngine(FocusOnly()).evaluate(topic, ctx, "bs-precondition")
    by_id = {c.concept_id: c for c in result.concepts}
    assert result.source == "gemini"
    assert by_id["bs-precondition"].completeness == 1.0  # the model's judgement is kept for the focus
    assert by_id["bs-halving"].completeness == 1.0  # credited although the model skipped it
    assert "bs-halving" not in result.missing_concepts
