"""Prompt manager.

Prompts are versioned templates. The version is logged with every call so
evaluation changes can be traced to prompt changes.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from string import Template

from app.schemas.enums import AssistanceLevel
from app.schemas.topics import Concept, TopicDetail

SYSTEM_TUTOR = """You are the reasoning service inside Explanix, a voice-first learning companion
built on the principle "learn by teaching". Students explain concepts aloud; you assess
their understanding against the REFERENCE KNOWLEDGE provided. Rules:
- Ground every judgement in the reference knowledge. Never invent concept or misconception ids.
- Be encouraging and concise; you are speaking to a student, aloud.
- Never reveal more than the requested assistance level allows.
- You only make recommendations. The application decides what is shown and when.
- Respond with JSON matching the requested schema and nothing else."""

LEVEL_INSTRUCTIONS: dict[AssistanceLevel, str] = {
    AssistanceLevel.SOCRATIC_QUESTION: (
        "Ask ONE guiding Socratic question that helps the learner recall the missing idea. Do not state the idea."
    ),
    AssistanceLevel.HINT: "Give ONE short hint that points toward the missing idea without stating it fully.",
    AssistanceLevel.PARTIAL_EXPLANATION: (
        "Explain part of the missing idea, leaving the final connection for the learner to make."
    ),
    AssistanceLevel.FULL_EXPLANATION: "Explain the missing idea clearly and completely in at most three sentences.",
}


@dataclass(frozen=True, slots=True)
class PromptTemplate:
    name: str
    version: str
    template: Template

    def render(self, **values: str) -> str:
        return self.template.substitute(**values)


EXPLANATION_ANALYSIS = PromptTemplate(
    "explanation_analysis",
    "v1",
    Template(
        """TASK: Analyse the learner's explanation of the topic.
For each concept the learner addressed, list which expected point ids they covered and which they missed,
and rate correctness. Identify misconceptions ONLY from the provided misconception list, and only those
the learner still holds in their most recent statements (ignore ones they have since corrected).

REFERENCE KNOWLEDGE:
$reference

CURRENT FOCUS CONCEPT: $focus

LEARNER TRANSCRIPT (most recent last):
$transcript"""
    ),
)

RECALL_CONTEXT = PromptTemplate(
    "recall_context",
    "v1",
    Template(
        """TASK: The learner has paused or hesitated. Decide whether this looks like a recall difficulty
and which concept / expected point they are most likely struggling to recall.

REFERENCE KNOWLEDGE:
$reference

LEARNER TRANSCRIPT (most recent last):
$transcript"""
    ),
)

SCAFFOLD = PromptTemplate(
    "scaffold",
    "v1",
    Template(
        """TASK: The learner has given permission for help with the concept "$concept_name".
ASSISTANCE LEVEL $level: $level_instruction
Missing idea to work toward: $missing_point

CONCEPT REFERENCE:
$concept_reference

LEARNER TRANSCRIPT (most recent last):
$transcript"""
    ),
)

TEACH_BACK = PromptTemplate(
    "teach_back",
    "v1",
    Template(
        """TASK: The learner received help and is now explaining the concept "$concept_name" back in their own words.
Judge whether they now understand it.

CONCEPT REFERENCE:
$concept_reference

LEARNER TEACH-BACK:
$transcript"""
    ),
)


def topic_reference(topic: TopicDetail) -> str:
    data = {
        "topic": topic.name,
        "concepts": [
            {
                "concept_id": c.id,
                "name": c.name,
                "definition": c.definition,
                "expected_points": [{"id": p.id, "text": p.text} for p in c.expected_points],
            }
            for c in topic.concepts
        ],
        "misconceptions": [
            {"misconception_id": m.id, "concept_id": m.concept_id, "statement": m.statement} for m in topic.misconceptions
        ],
    }
    return json.dumps(data, indent=1)


def concept_reference(concept: Concept) -> str:
    return json.dumps(
        {
            "name": concept.name,
            "definition": concept.definition,
            "essential_facts": concept.essential_facts,
            "expected_points": [p.text for p in concept.expected_points],
        },
        indent=1,
    )
