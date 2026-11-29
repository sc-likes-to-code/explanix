import pytest

from app.engines.intervention.consent_controller import ConsentController, interpret_utterance
from app.schemas.enums import ConsentDecision as D
from app.schemas.enums import ConsentSource


@pytest.mark.parametrize(
    ("utterance", "expected"),
    [
        ("yes", D.YES),
        ("Yeah, sure!", D.YES),
        ("okay please", D.YES),
        ("help me", D.HELP_ME),
        ("I'm stuck", D.HELP_ME),
        ("can you give me a hint", D.HELP_ME),
        ("just tell me the answer", D.EXPLICIT_ANSWER_REQUEST),
        ("what's the answer?", D.EXPLICIT_ANSWER_REQUEST),
        ("no", D.NO),
        ("nope, I'll try", D.NO),
        ("let me try again", D.NO),
        ("wait", D.WAIT),
        ("hold on a second", D.WAIT),
        ("not yet, still thinking", D.WAIT),
        ("", D.UNANSWERED),
        ("   ", D.UNANSWERED),
        (None, D.UNANSWERED),
    ],
)
def test_interpretation(utterance, expected):
    assert interpret_utterance(utterance) == expected


@pytest.mark.parametrize(
    "utterance",
    ["don't help me", "please don't tell me", "do not give me the answer"],
)
def test_negated_help_is_not_consent(utterance):
    decision = interpret_utterance(utterance)
    assert not decision.grants_assistance
    assert decision in (D.NO, D.UNCLEAR)


@pytest.mark.parametrize("utterance", ["okay let me try", "yes but wait", "no, help me"])
def test_mixed_signals_are_unclear_and_never_grant(utterance):
    assert interpret_utterance(utterance) == D.UNCLEAR
    assert not D.UNCLEAR.grants_assistance


@pytest.mark.parametrize("utterance", ["the mitochondria", "banana", "photosynthesis uses light"])
def test_unrelated_speech_is_unclear(utterance):
    assert interpret_utterance(utterance) == D.UNCLEAR


def test_granting_set():
    assert {d for d in D if d.grants_assistance} == {D.YES, D.HELP_ME, D.EXPLICIT_ANSWER_REQUEST}


def test_controller_rejects_submitting_interpretations():
    controller = ConsentController()
    with pytest.raises(ValueError):
        controller.resolve(decision=D.UNANSWERED, utterance=None, source=ConsentSource.BUTTON)


def test_controller_button_decision_passthrough():
    result = ConsentController().resolve(decision=D.NO, utterance=None, source=ConsentSource.BUTTON)
    assert result.decision == D.NO and not result.granted
