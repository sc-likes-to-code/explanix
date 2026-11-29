# Testing

Run everything with one command:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/check.ps1     # or ./scripts/check.sh
```

## Backend (pytest)

There are 204 collected tests: 203 run by default, and the live Gemini test is skipped unless a key is set. These counts are from the 2026-11-29 run.

| File | Tests | Covers |
|---|---|---|
| `tests/unit/test_caie_state_machine.py` | 39 | The transition table and illegal transitions. Checkpoints at `k × T_interval`, with at most N requests. Unanswered never assists. Yes, no, wait and help; a bare yes with no open request grants nothing; explicit answer requests; all three timeout behaviours; pause and resume; teach-back. |
| `tests/unit/test_caie_holds_and_speaking_time.py` | 17 | The thinking-time clock is held while Explanix or the learner speaks, the remaining time is preserved, the 120 s hold cap, duplicate and interrupted signals, pause clearing holds, `SpeakingClock` |
| `tests/unit/test_consent_controller.py` | 29 | Utterance interpretation, including negations ("no, don't help me"), mixed signals resolving to `unclear`, and empty input resolving to `unanswered` |
| `tests/unit/test_preferences_and_timer.py` | 14 | `T_max = T_interval × (N + 1)`, preset and interval consistency, the 5–300 s bounds, `RecallTimer` |
| `tests/unit/test_engines.py` | 25 | The heuristic evaluator, misconception detection and resolution, the AI evaluator discarding unknown ids, the AI-error fallback, scaffolding levels, mastery classification |
| `tests/unit/test_gemini_provider_offline.py` | 17 | The real `GeminiProvider` with a fake SDK call: request config, parsing, error mapping (timeout, `APIError` 429, network), the evaluation and scaffold fallbacks, the CAIE level not being overridden. No network. |
| `tests/unit/test_schema_consistency.py` | 18 | Record fields against migration columns, and enum values against CHECK constraints (parsed with pglast) |
| `tests/unit/test_config_and_repository.py` | 10 | Config validation (production refuses dev auth, the memory DB and wildcard CORS), the Supabase repository against `httpx.MockTransport`, the malformed-UUID guard |
| `tests/api/test_api.py` | 17 | The full HTTP flow, ownership (404 for other users), validation errors, the rate limit, HS256 token verification, sample data labelling, the session list, declined vs unanswered in reports, no concept advance mid-recall |
| `tests/api/test_caie_scenarios.py` | 10 | The CAIE through the API and WS: duplicate yes and no, refresh or reconnect restoring the pending request, a disconnect during a request, timeout without consent, completing mid-request or mid-teach-back, pause during a request, resuming before authorization |
| `tests/api/test_speaking_time_api.py` | 4 | `minutes_explaining` and `speaking_seconds` end to end, idle time not counted, disconnect mid-speech, speech while paused |
| `tests/api/test_websocket.py` | 3 | The AUTH handshake, rejection close codes, events and ticks over the socket |
| `tests/live/test_gemini_live.py` | 1 | **Live** structured-output call to Gemini. Skipped without `GEMINI_API_KEY`. |

See [CAIE_VERIFICATION.md](CAIE_VERIFICATION.md) for how these map to the 18 required CAIE scenarios.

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

There are 48 tests in 8 files:

| File | Covers |
|---|---|
| `stores/__tests__/session-reducer.test.ts` | Event deduplication (REST and WS), the consent prompt lifecycle, restoring a pending request from a snapshot, partial and final transcripts, pause, resume and complete, snapshot override |
| `constants/__tests__/learning.test.ts` | `maxWaitSeconds`, the preset intervals |
| `lib/__tests__/lib.test.ts` | `safeNext` open-redirect protection, formatters including `formatMinuteValue` |
| `lib/__tests__/preferences.test.ts` | Dirty-state comparison for the settings save bar (`preferencesEqual`) |
| `services/voice/__tests__/energy-vad.test.ts` | VAD attack and release hysteresis |
| `components/intervention/__tests__/consent-card.test.tsx` | Yes and No actions, the "staying quiet means no" copy, the busy state |
| `components/ui/__tests__/segmented.test.tsx` | Selected-state contrast classes for the light and dark tones |
| `components/learning/__tests__/transcript.test.tsx` | Following new messages, no forced scroll while reading older ones, the "New messages" jump button |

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
