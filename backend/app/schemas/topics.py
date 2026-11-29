"""Knowledge-base schemas: the reference material explanations are evaluated against."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class Difficulty(str, Enum):
    INTRODUCTORY = "introductory"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


class ExpectedPoint(BaseModel):
    id: str
    text: str
    # Phrases that signal the point was made. Used by the deterministic
    # evaluator and given to Gemini as grounding.
    keywords: list[str] = Field(default_factory=list)
    min_matches: int = Field(default=1, ge=1)


class ConceptRelationship(BaseModel):
    target_concept_id: str
    relation: str


class Concept(BaseModel):
    id: str
    name: str
    definition: str
    essential_facts: list[str]
    relationships: list[ConceptRelationship] = Field(default_factory=list)
    expected_points: list[ExpectedPoint]
    socratic_questions: list[str] = Field(default_factory=list)
    hints: list[str] = Field(default_factory=list)


class MisconceptionDefinition(BaseModel):
    id: str
    concept_id: str
    statement: str
    correction: str
    indicators: list[str]


class TopicSummary(BaseModel):
    id: str
    subject: str
    name: str
    description: str
    difficulty: Difficulty
    estimated_minutes: int
    concept_count: int
    accent: str = Field(description="Design token name for the subject colour")


class TopicDetail(TopicSummary):
    concepts: list[Concept]
    misconceptions: list[MisconceptionDefinition]
    example_questions: list[str]
