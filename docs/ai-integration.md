# AI integration (Google Gemini)

**Status.** The code is complete and unit-tested against a mock provider. It has **not** been exercised against the live Gemini API in this repository, because no key was available. `tests/live/test_gemini_live.py` runs automatically once `GEMINI_API_KEY` is set:

```powershell
cd backend; $env:GEMINI_API_KEY="..."; .venv\Scripts\python -m pytest -m live -q
```

## Where Gemini is used

| Step | Code | Fallback when the AI is unavailable or errors |
|---|---|---|
| Explanation analysis: coverage, correctness, misconceptions | `engines/evaluation/evaluation_engine.py` → `ReasoningService.analyze_explanation` | `HeuristicEvaluator`: keyword matching against `expected_points` and misconception `indicators` |
| Scaffold generation, at the authorised level only | `engines/scaffolding/scaffolding_engine.py` → `generate_scaffold` | The topic's Socratic questions and hints, then a partial explanation from the definition and facts, then the full definition |
| Recall-context analysis, teach-back evaluation | `ReasoningService.analyze_recall_context`, `evaluate_teach_back` | Implemented, but **not yet wired** into the orchestrator. This is the next step. |

`EVALUATION_UPDATED.payload.source` is either `gemini` or `heuristic`, so you can always see which path produced a result.

## Design

- **Provider protocol.** `ai/provider.py` defines `LLMProvider.generate_structured(system, prompt, schema)`.
  - `GeminiProvider` uses `google-genai`: `client.aio.models.generate_content` with `response_mime_type="application/json"`, `response_schema=<pydantic model>`, and `temperature=0.2`.
  - Each call is wrapped in `asyncio.wait_for(GEMINI_TIMEOUT_SECONDS)`.
  - It reads `response.parsed`, falling back to tolerant JSON extraction (`ai/parser.py`), then validates with Pydantic.
- **Mock provider.** `MockProvider` holds handlers per schema for tests. A schema without a handler raises `AINotConfiguredError`; it never returns invented content.
- **Structured outputs only.** The schemas in `ai/schemas.py` are `ExplanationAnalysis`, `ConceptAnalysis`, `MisconceptionFinding`, `RecallContextAnalysis`, `ScaffoldMessage` and `TeachBackEvaluation`.
- **Grounding.** Prompts include the topic reference from the knowledge base. The model may only cite expected-point ids and misconception ids from that reference. Unknown ids are discarded (`AIEvaluator`, `MisconceptionDetector.validate`).
- **Versioned prompts.** Prompts live in `ai/prompts.py` as `PromptTemplate(name, version, template)`: `explanation_analysis`, `recall_context`, `scaffold` and `teach_back`, all at `v1`. Bump the version when you change wording, so evaluations can be compared.
- **Safety by construction.** The model never decides *whether* to help; that is the CAIE's job. A scaffold request carries the level the CAIE chose. The model only words the scaffold: its `recommended_level` is ignored (`test_scaffold_level_is_decided_by_caie_not_gemini`). Every provider failure, including network errors, becomes `AIProviderError`, so the deterministic fallback always applies. Gemini is **not yet verified against the live API**.
- **Bounded context.** `ai/context.py` (`ConversationContext`) keeps a bounded window of recent turns.

## Configuration

```
GEMINI_API_KEY=...            # backend/.env only — never NEXT_PUBLIC_*
GEMINI_MODEL=gemini-2.5-flash
GEMINI_TIMEOUT_SECONDS=20
AI_PROVIDER=                  # auto: gemini when a key is set, else mock (deterministic fallbacks)
```

When you change the model, run the live test and check the structured-output behaviour, especially how `response.parsed` is populated.
