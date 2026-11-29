"""Structured output schemas requested from the LLM.

Kept intentionally flat (no dicts, no unions) so they translate cleanly into
Gemini's ``response_schema``. Every field is validated again by the backend
before anything is acted on.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ConceptAnalysis(BaseModel):
    concept_id: str
    covered_point_ids: list[str]
    missing_point_ids: list[str]
    correctness: float = Field(ge=0, le=1, description="0 = wrong, 1 = fully correct")
    clarity_score: float = Field(default=1.0, ge=0, le=1)
    relationship_score: float = Field(default=1.0, ge=0, le=1)
    terminology_score: float = Field(default=1.0, ge=0, le=1)


class MisconceptionFinding(BaseModel):
    misconception_id: str = Field(description="An id from the provided misconception list")
    evidence: str = Field(description="The learner's words that show the misconception")
    incorrect_claim: str = ""
    underlying_error: str = ""
    correct_understanding: str = ""
    why_incorrect: str = ""
    suggested_next_action: str = ""
    confidence: float = Field(default=0.8, ge=0, le=1)
    severity: Literal["low", "medium", "high"] = "medium"


class ExplanationAnalysis(BaseModel):
    """Explanation analysis + concept extraction + misconception detection."""

    overall_status: Literal["correct", "incomplete", "incorrect", "uncertain"] = "incomplete"
    concepts: list[ConceptAnalysis]
    misconceptions: list[MisconceptionFinding] = Field(default_factory=list)
    correct_claims: list[str] = Field(default_factory=list)
    incorrect_claims: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.8, ge=0, le=1)
    suggested_socratic_question: str = ""
    suggested_intervention_type: Literal[
        "continue_listening",
        "ask_socratic_question",
        "recommend_recall_clue",
        "recommend_contextual_hint",
        "recommend_direct_explanation",
        "evaluate_teach_back",
    ] = "continue_listening"
    recommended_next_action: str = ""
    feedback: str = Field(description="One or two encouraging sentences, no answers revealed")


class RecallContextAnalysis(BaseModel):
    likely_struggling_with_concept_id: str | None
    missing_point_id: str | None
    is_recall_difficulty: bool
    recommended_action: Literal["continue_listening", "consider_permission_request", "ask_socratic_question"] = (
        "continue_listening"
    )
    confidence: float = Field(default=0.7, ge=0, le=1)
    rationale: str


class ScaffoldMessage(BaseModel):
    """Recall clue / contextual hint / direct answer / explanation, at a given level."""

    message: str = Field(description="What Explanix says to the learner. Max 3 sentences.")
    recommended_level: int = Field(ge=1, le=4, description="The level the model believes is appropriate")


class TeachBackEvaluation(BaseModel):
    understood: bool
    genuine_understanding: bool = True
    correctness: float = Field(ge=0, le=1)
    completeness: float = Field(ge=0, le=1)
    correct_parts: list[str] = Field(default_factory=list)
    remaining_misconceptions: list[str] = Field(default_factory=list)
    missing_relationships: list[str] = Field(default_factory=list)
    needs_further_assistance: bool = False
    recommended_next_action: str = ""
    feedback: str
