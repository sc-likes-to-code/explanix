"""Structured output schemas requested from the LLM.

Kept intentionally flat (no dicts, no unions) so they translate cleanly into
Gemini's ``response_schema``. Every field is validated again by the backend
before anything is acted on.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class ConceptAnalysis(BaseModel):
    concept_id: str
    covered_point_ids: list[str]
    missing_point_ids: list[str]
    correctness: float = Field(ge=0, le=1, description="0 = wrong, 1 = fully correct")


class MisconceptionFinding(BaseModel):
    misconception_id: str = Field(description="An id from the provided misconception list")
    evidence: str = Field(description="The learner's words that show the misconception")


class ExplanationAnalysis(BaseModel):
    """Explanation analysis + concept extraction + misconception detection."""

    concepts: list[ConceptAnalysis]
    misconceptions: list[MisconceptionFinding]
    feedback: str = Field(description="One or two encouraging sentences, no answers revealed")


class RecallContextAnalysis(BaseModel):
    likely_struggling_with_concept_id: str | None
    missing_point_id: str | None
    is_recall_difficulty: bool
    rationale: str


class ScaffoldMessage(BaseModel):
    """Socratic question / hint / partial or full explanation, at a given level."""

    message: str = Field(description="What Explanix says to the learner. Max 3 sentences.")
    recommended_level: int = Field(ge=1, le=4, description="The level the model believes is appropriate")


class TeachBackEvaluation(BaseModel):
    understood: bool
    correctness: float = Field(ge=0, le=1)
    completeness: float = Field(ge=0, le=1)
    feedback: str
