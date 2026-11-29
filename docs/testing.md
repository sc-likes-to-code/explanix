# Testing

Run everything with one command:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/check.ps1     # or ./scripts/check.sh
```

## Backend (pytest)

There are 133 collected tests: 132 run by default, and the live Gemini test is skipped unless a key is set.

| File | Tests | Covers |
|---|---|---|
| `tests/unit/test_caie_state_machine.py` | 35 | The transition table and illegal transitions. Checkpoints at `k × T_interval`, with at most N requests. Unanswered is recorded as `unanswered` and never assists. Yes, no, wait and help, explicit answer requests, all three timeout behaviours, pause and resume, teach-back. |
| `tests/unit/test_consent_controller.py` | 29 | Utterance interpretation, including negations ("no, don't help me"), mixed signals resolving to `unclear`, and empty input resolving to `unanswered` |
| `tests/unit/test_preferences_and_timer.py` | 14 | `T_max = T_interval × (N + 1)`, preset and interval consistency, the 5–300 s bounds, `RecallTimer` |
| `tests/unit/test_engines.py` | 25 | The heuristic evaluator, misconception detection and resolution, the AI evaluator discarding unknown ids, the AI-error fallback, scaffolding levels, mastery classification |
| `tests/unit/test_config_and_repository.py` | 9 | Config validation (production refuses dev auth, the memory DB and wildcard CORS) and the repository contract |
| `tests/api/test_api.py` | 17 | The full HTTP flow, ownership (404 for other users), validation errors, the rate limit, HS256 token verification, sample data labelling, the session list, declined vs unanswered in reports, no concept advance mid-recall |
| `tests/api/test_websocket.py` | 3 | The AUTH handshake, rejection close codes, events and ticks over the socket |
| `tests/live/test_gemini_live.py` | 1 | **Live** structured-output call to Gemini. Skipped without `GEMINI_API_KEY`. |

**Test doubles are explicit.** The tests use:

- `FakeClock`, an injected clock, so timer tests never sleep;
- `InMemoryRepository`;
- `MockProvider`, with handlers per schema.

Nothing is patched globally.

The tests do **not** cover:

- the Supabase repository against a real Supabase instance;
- Gemini, beyond the single live test;
- real microphone or STT behaviour.

```powershell
cd backend
.venv\Scripts\python -m pytest -q
.venv\Scripts\python -m ruff check app tests
.venv\Scripts\python -m ruff format --check app tests
```

## Frontend (Vitest + Testing Library)

There are 27 tests in 5 files:

| File | Covers |
|---|---|
| `stores/__tests__/session-reducer.test.ts` | Event deduplication (REST and WS), the consent prompt lifecycle, partial and final transcripts, pause, resume and complete, snapshot override |
| `constants/__tests__/learning.test.ts` | `maxWaitSeconds`, the preset intervals |
| `lib/__tests__/lib.test.ts` | `safeNext` open-redirect protection, formatters |
| `services/voice/__tests__/energy-vad.test.ts` | VAD attack and release hysteresis |
| `components/intervention/__tests__/consent-card.test.tsx` | Yes and No actions, the "staying quiet means no" copy, the busy state |

```powershell
cd frontend
npm run typecheck
npm run lint
npm test
npm run build
```

## Database

`python scripts/check_sql.py` parses every migration and seed with the PostgreSQL parser (pglast). It checks **syntax only**: it doesn't execute the migrations or test RLS. Apply them to a Supabase development project to validate them fully.

## Manual end-to-end check

This flow was performed during development. The live session is one stretch of it.

1. Start the backend on port 8000 and the frontend.
2. Sign in with development mode. The dashboard shows labelled sample data.
3. Go to Learn and choose Newton's Laws, a custom 5 s interval, and twice.
4. Type "…That's called… um, I forgot the word." The state moves to Thinking time.
5. After 5 s, request 1 of 2 appears and is spoken. Leave it unanswered. It is recorded as `unanswered`, and request 2 follows.
6. At 15 s the request times out, and the session keeps listening. No help is given.
7. End the session. The report shows the concept outcomes and the intervention counts.
