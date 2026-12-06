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

SYSTEM_TUTOR = """You are the educational reasoning engine inside Explanix, a voice-first
learning companion built on the principle "Learn by Teaching". Students explain concepts aloud
in their own words; you assess their conceptual understanding against the REFERENCE KNOWLEDGE.

Mandatory rules:
- Ground every judgement in the REFERENCE KNOWLEDGE. Never invent concept, point, or misconception ids.
- Evaluate conceptual understanding, logical relationships, and clarity — never penalize informal
  phrasing, accent artifacts, or missing technical jargon when the underlying idea is right.
- Distinguish an incomplete or unfinished explanation from an incorrect conceptual belief.
- If the learner has not provided enough evidence, or discusses out-of-scope material, set
  overall_status to "uncertain" rather than guessing.
- Never reveal answers prematurely or exceed the authorized assistance level.
- You only make recommendations; the backend CAIE state machine owns consent and interventions.
- Respond with valid JSON matching the requested schema and nothing else."""

LEVEL_INSTRUCTIONS: dict[AssistanceLevel, str] = {
    AssistanceLevel.SOCRATIC_QUESTION: (
        "Level 1 (Recall clue): Give ONE brief cue or targeted Socratic question that nudges the learner "
        "to retrieve the missing idea themselves. Do not state the answer."
    ),
    AssistanceLevel.HINT: (
        "Level 2 (Contextual hint): Give ONE short contextual hint showing how related ideas connect, "
        "without giving away the full answer."
    ),
    AssistanceLevel.PARTIAL_EXPLANATION: (
        "Level 3 (Direct answer): Clearly provide the specific missing conceptual element or direct answer "
        "and invite the learner to connect it to their explanation."
    ),
    AssistanceLevel.FULL_EXPLANATION: (
        "Level 4 (Explanation): Provide a clear, deeper explanation with reasoning and a concrete example "
        "in at most three sentences."
    ),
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
    "v3",
    Template(
        """TASK: Analyse the learner's explanation of the topic (language: $language).
1. For EVERY concept in the reference knowledge that the transcript addresses (not only the current
   focus concept; one statement can cover several concepts), list covered and missing expected point
   ids, and score correctness, clarity_score, relationship_score, and terminology_score (0..1).
2. Accept informal-but-correct explanations (e.g., describing inertia without naming "inertia").
3. Do NOT treat an unfinished or incomplete explanation as a misconception.
4. Identify misconceptions ONLY from the provided misconception list, and ONLY those still held in
   the learner's most recent statements (ignore ones they have since self-corrected).
5. Set overall_status to "correct", "incomplete", "incorrect", or "uncertain" (if evidence is insufficient).
6. Suggest one targeted Socratic question that does NOT repeat already-answered ideas or previous hints.

REFERENCE KNOWLEDGE:
$reference

CURRENT FOCUS CONCEPT (where the learner is expected to be; still score every concept addressed): $focus
PREVIOUSLY DELIVERED HINTS (do not repeat): $previous_hints

LEARNER TRANSCRIPT (most recent last):
$transcript"""
    ),
)

RECALL_CONTEXT = PromptTemplate(
    "recall_context",
    "v2",
    Template(
        """TASK: The learner has paused, hesitated, or made repeated incomplete attempts.
Assess whether this indicates a recall difficulty and which concept/point they are struggling with.
Never treat silence as consent; only recommend whether CAIE should consider asking permission.

REFERENCE KNOWLEDGE:
$reference

LEARNER TRANSCRIPT (most recent last):
$transcript"""
    ),
)

SCAFFOLD = PromptTemplate(
    "scaffold",
    "v2",
    Template(
        """TASK: The learner has authorized help with the concept "$concept_name" (language: $language).
ASSISTANCE LEVEL $level: $level_instruction
Missing idea to address: $missing_point
Previously delivered hints (do NOT repeat these): $previous_hints

CONCEPT REFERENCE:
$concept_reference

LEARNER TRANSCRIPT (most recent last):
$transcript"""
    ),
)

TEACH_BACK = PromptTemplate(
    "teach_back",
    "v2",
    Template(
        """TASK: The learner received assistance and is now explaining "$concept_name" back in their own words
(language: $language).
Evaluate whether they genuinely understand the concept rather than merely repeating memorized wording.
Identify correct parts, any remaining misconceptions, missing conceptual relationships, and whether
further assistance is needed.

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
                "essential_facts": c.essential_facts,
                "relationships": [{"target_concept_id": r.target_concept_id, "relation": r.relation} for r in c.relationships],
                "expected_points": [{"id": p.id, "text": p.text} for p in c.expected_points],
                "socratic_questions": c.socratic_questions,
            }
            for c in topic.concepts
        ],
        "misconceptions": [
            {
                "misconception_id": m.id,
                "concept_id": m.concept_id,
                "statement": m.statement,
                "correction": m.correction,
            }
            for m in topic.misconceptions
        ],
        "examples": topic.example_questions,
    }
    return json.dumps(data, indent=1)


def concept_reference(concept: Concept) -> str:
    return json.dumps(
        {
            "name": concept.name,
            "definition": concept.definition,
            "essential_facts": concept.essential_facts,
            "relationships": [{"target_concept_id": r.target_concept_id, "relation": r.relation} for r in concept.relationships],
            "expected_points": [p.text for p in concept.expected_points],
            "socratic_questions": concept.socratic_questions,
            "hints": concept.hints,
        },
        indent=1,
    )
