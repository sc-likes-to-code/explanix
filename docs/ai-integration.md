# AI integration (Google Gemini)

**Status.** The code is complete and unit-tested against `MockProvider` and offline `GeminiProvider` SDK doubles. It has **not** been exercised against the live Gemini API in this repository because no key was available. `tests/live/test_gemini_live.py` runs automatically once `GEMINI_API_KEY` is set:

```powershell
cd backend; $env:GEMINI_API_KEY="..."; .venv\Scripts\python -m pytest -m live -q
```

## Where Gemini is used

| Step | Code | Fallback when the AI is unavailable or errors |
|---|---|---|
| Explanation analysis: conceptual correctness, completeness, quality, uncertainty, misconceptions | `engines/evaluation/evaluation_engine.py` → `ReasoningService.analyze_explanation` | `HeuristicEvaluator`: deterministic keyword grounding + misconception indicators |
| Progressive 5-level scaffolding (Levels 1–4 wording at CAIE-authorized level) | `engines/scaffolding/scaffolding_engine.py` → `generate_scaffold` | Knowledge-base Socratic questions, hints, direct-answer points, and definitions (deduplicating `delivered_hints`) |
| Teach-back evaluation (Level 5: genuine understanding vs repetition) | `orchestrator/session_orchestrator.py` → `ReasoningService.evaluate_teach_back` | Deterministic teach-back coverage + misconception check |
| Recall-context analysis (advisory only) | `ReasoningService.analyze_recall_context` | Deterministic `RecallDetector` (silence & phrase patterns) |

`EVALUATION_UPDATED.payload.source` is either `gemini` or `heuristic`, and `EVALUATION_UPDATED.payload.teach_back` is attached when a teach-back response is evaluated.

## Design & Educational Reasoning Pipeline

- **Provider protocol (`ai/provider.py`):** `LLMProvider.generate_structured(system, prompt, schema)`
  - `GeminiProvider` uses `google-genai` (`response_mime_type="application/json"`, `response_schema=<pydantic model>`, `temperature=0.2`), wrapped in `asyncio.wait_for(GEMINI_TIMEOUT_SECONDS)` with controlled retries (`GEMINI_MAX_RETRIES`, default `1`) on transient `429`/5xx/connection errors.
  - Reads `response.parsed` or falls back to `ai/parser.py`, then validates with Pydantic. Every failure maps to `AIProviderError`.
- **Structured evaluation schemas (`ai/schemas.py`, `schemas/learning.py`):**
  - `ExplanationAnalysis` / `ExplanationEvaluation`: `overall_status` (`correct`, `incomplete`, `incorrect`, `uncertain`), per-concept `clarity_score`, `relationship_score`, `terminology_score`, `correct_claims`, `incorrect_claims`, `missing_concepts`, `evidence`, `confidence`, `suggested_socratic_question`, `suggested_intervention_type`, and `recommended_next_action`.
  - `MisconceptionFinding` / `DetectedMisconception`: `incorrect_claim`, `underlying_error`, `correct_understanding`, `why_incorrect`, `suggested_remediation`, `confidence`, `severity`, deduplicated per session.
  - `TeachBackEvaluation`: evaluates `understood`, `genuine_understanding`, `correct_parts`, `remaining_misconceptions`, `missing_relationships`, and `needs_further_assistance`.
- **Knowledge grounding & non-penalization:**
  - Prompts (`ai/prompts.py`, all at `v2`) ground every evaluation in `topic_reference(topic)` (definitions, essential facts, relationships, expected points, Socratic questions, and curated misconceptions).
  - Informal-but-correct explanations (e.g., describing inertia without naming "inertia") and unfinished explanations are not misclassified as misconceptions; insufficient evidence yields `overall_status="uncertain"`.
  - Unknown concept, expected-point, or misconception IDs from the model are discarded.
- **Session-isolated context (`ai/context.py`):**
  - `ConversationContext` is scoped per `SessionRuntime` (`session_id`, `user_id`, `language`, `delivered_hints`) with bounded message/character windows so context never leaks across users or sessions and hints are not repeated.
- **Five-level scaffolding & CAIE boundaries:**
  - Level 1: Recall clue (`SOCRATIC_QUESTION`), Level 2: Contextual hint (`HINT`), Level 3: Direct answer (`PARTIAL_EXPLANATION`), Level 4: Deeper explanation (`FULL_EXPLANATION`), Level 5: Teach-back (`TEACH_BACK`).
  - **CAIE remains authoritative:** Gemini can recommend an intervention type or scaffolding level, but it can never grant consent, bypass `permission_request_limit`, treat silence as consent, or transition CAIE state. Assisted concepts are never recorded as `independent` recall.

## Learning Metrics & Task 7 Persistence Notes

`ReportService` populates multi-dimensional metrics under `LearningReport.extra["learning_metrics"]` (without breaking existing PostgreSQL CHECK constraints):
- Separate counts for `independent_recall`, `self_corrected`, `hint_assisted`, `direct_answer_assisted`, `explanation_assisted`, `needs_revision`, and misconception resolution (`independently` vs `with_assistance` vs `open`).
- **Task 7 database/persistence recommendations:** To persist the new Task 6 dimensions directly in SQL tables (rather than `learning_sessions.report` JSONB), Task 7 should add:
  1. `teach_back_attempts` / `teach_back_passed` columns on `session_concepts`.
  2. `clarity_score`, `relationship_score`, `terminology_score` columns on `session_concepts` (or an `evaluation_snapshots` table).
  3. `severity`, `confidence`, `underlying_error`, `suggested_remediation` columns on `misconceptions`.

## Configuration (`backend/.env` only)

```
GEMINI_API_KEY=...            # backend/.env only — never NEXT_PUBLIC_*
GEMINI_MODEL=gemini-2.5-flash
GEMINI_TIMEOUT_SECONDS=20
GEMINI_MAX_RETRIES=1
AI_PROVIDER=                  # auto: gemini when a key is set, else mock (deterministic fallbacks)
```
