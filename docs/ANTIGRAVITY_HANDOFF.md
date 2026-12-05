# Explanix: engineering handoff to Antigravity

**State on 2026-11-29, after the stabilization pass (Tasks 1–4).**

| Check | Result |
|---|---|
| Backend | 203 passed, 1 live test skipped; ruff lint and format clean |
| Frontend | 48 tests pass; `tsc` and ESLint clean; `next build` succeeds |
| SQL | All 3 migrations and the seed parse (pglast); schema-consistency tests pass |

Everything runs locally with **no credentials**: development auth, the in-memory database, and the heuristic evaluator with knowledge-base scaffolds.

Gemini, the Supabase database and Supabase Auth are implemented and tested against doubles, but **none has been run against the real service.**

Companion documents:
- [IMPLEMENTATION_AUDIT.md](IMPLEMENTATION_AUDIT.md): status of every integration.
- [CAIE_VERIFICATION.md](CAIE_VERIFICATION.md): the consent-engine audit and its test map.
- [api.md](api.md), [database.md](database.md), [state-machine.md](state-machine.md), [voice-architecture.md](voice-architecture.md), [testing.md](testing.md).

---

## 1. Architecture and technology stack

```
Next.js 16 (App Router, React 19, TS strict, Tailwind v4, Motion, zustand)
   │  REST /api/v1/*   (commands + snapshots)        Bearer <Supabase JWT> | none in dev
   │  WS   /ws/learning/{id} (pushed events, 1 s server ticks)   first msg {"type":"AUTH"}
   ▼
FastAPI (Pydantic v2, pydantic-settings, httpx, PyJWT, google-genai)
   api/v1/routes.py · websocket/learning_ws.py
        ▼
   SessionOrchestrator ── per-session SessionRuntime (in memory, asyncio.Lock)
        ├─ InterventionService (CAIE, pure, injected clock)
        ├─ ConsentController · RecallDetector · InterventionPolicy · RecallTimer
        ├─ EvaluationEngine (AIEvaluator → Gemini | heuristic fallback)
        ├─ ScaffoldingEngine (Gemini wording | knowledge-base fallback)
        ├─ MisconceptionEngine · MasteryEngine · ListeningEngine · SpeakingClock
        └─ Repository (InMemoryRepository | SupabaseRepository → PostgREST, service role)
```

Everything is wired once in `backend/app/core/container.py` (`build_container(settings, repo=, provider=, clock=)`).

## 2. Important directories and files

| Path | What it is |
|---|---|
| `backend/app/engines/intervention/intervention_service.py` | The CAIE coordinator. `InterventionService` methods return `Effects`. |
| `backend/app/engines/intervention/intervention_state.py` | `TRANSITIONS`, `transition()`, `IllegalTransitionError` |
| `backend/app/orchestrator/session_orchestrator.py` | Applies effects, persists, then publishes. `_runtime`, `_commit`, `_apply_effects`. |
| `backend/app/orchestrator/runtime.py` | `SessionRuntime`: record, intervention, listening, speaking, lock |
| `backend/app/schemas/` | `enums.py` (the shared vocabulary), `events.py`, `learning.py`, `dashboard.py`, `preferences.py` |
| `backend/app/models/records.py` | Database records (one per table) |
| `backend/app/core/` | `config.py` (Settings and its validation), `security.py`, `errors.py`, `rate_limit.py`, `container.py` |
| `backend/app/knowledge/topics/*.json` | The knowledge base: Photosynthesis, Newton's Laws, Binary Search |
| `frontend/src/components/learning/live-session.tsx` | The live session client |
| `frontend/src/stores/session-reducer.ts` | Pure reducer with event-id deduplication; `consentFromSnapshot` |
| `frontend/src/services/` | `api-client.ts`, `learning-socket.ts`, `voice/*` |
| `frontend/src/types/api.ts`, `events.ts` | TypeScript mirrors of the backend schemas. Keep them in sync. |
| `database/migrations/` | `…0001_initial_schema.sql`, `…0002_row_level_security.sql`, `…0003_speaking_time.sql` |
| `scripts/check.ps1` / `check.sh`, `scripts/check_sql.py` | The full validation |

## 3. Frontend pages and components

**Pages (`frontend/src/app`)**

| Route | Page |
|---|---|
| `/` | Landing page, including the interactive `caie-explainer` |
| `/sign-in`, `/sign-up` | `(auth)` group, `auth-form.tsx` |
| `/dashboard` | `(app)` group: stats (`minutes_explaining`), recent sessions, mastery, labelled sample data |
| `/learn` | `learn-setup.tsx`, `timing-settings.tsx` |
| `/session/[id]` | `live-session.tsx` |
| `/reports`, `/reports/[id]` | `report-view.tsx` |
| `/settings` | `settings-view.tsx`, with a dirty-tracked save bar (`lib/preferences.ts`) |

**Components (`frontend/src/components`)**
- **`ui/`:** button, card, segmented (with a `tone` prop: light or dark), input, select, switch, slider, tabs, dialog, badge, progress, sonner, and others.
- **`learning/`:** state-indicator, transcript (its own scroll container that follows new messages, with a "New messages" button), concept-progress, timing-settings, learn-setup, live-session.
- **`intervention/`:** consent-card.
- **`voice/`:** voice-orb.
- **`dashboard/`**, **`reports/`**, **`landing/`**.
- **`layout/`:** providers, auth-provider, auth-form, app-shell.

**Hooks:** `use-api`, `use-voice-input`, `use-media-query`.

## 4. FastAPI modules and responsibilities

| Module | Responsibility |
|---|---|
| `api/v1/routes.py` | REST endpoints, with `UserDep` (auth) and `ContainerDep` |
| `websocket/learning_ws.py` | AUTH handshake, snapshot on connect, client messages, 1 s ticker; on disconnect, calls `orchestrator.client_disconnected` |
| `orchestrator/session_orchestrator.py` | All session commands: `create_session`, `submit_speech`, `submit_consent`, `speech_activity`, `assistant_speech`, `pause`, `resume`, `complete`, `tick`, `view` |
| `orchestrator/event_bus.py` | In-process pub/sub per session (single instance) |
| `engines/intervention/*` | The CAIE (see §12) |
| `engines/evaluation/evaluation_engine.py` | `EvaluationEngine`, `AIEvaluator`, heuristic evaluator |
| `engines/scaffolding/scaffolding_engine.py` | `ScaffoldingEngine.generate(concept, level, …)` returns a `Scaffold(level, message, source)` |
| `engines/misconception`, `engines/mastery` | Detection and resolution; outcome classification |
| `engines/listening/listening_engine.py`, `speaking_clock.py` | Transcript segmentation and the server STT/TTS protocols (unimplemented); `SpeakingClock` |
| `ai/` | `provider.py` (`GeminiProvider`, `MockProvider`, `AIProviderError`), `reasoning_service.py`, `prompts.py`, `schemas.py`, `parser.py`, `context.py` |
| `services/` | `dashboard_service`, `report_service`, `preference_service`, `topic_service`, `session_metrics` (`active_duration_seconds`, `speaking_seconds`) |
| `database/` | `repository.py` (the protocol), `memory_repository.py`, `supabase_repository.py` |

## 5. REST endpoints (all under `/api/v1`)

| Method & path | Response |
|---|---|
| `GET /health` | Status, plus which AI provider, database backend and auth mode are active |
| `POST /auth/session` | The current user (`is_development_user`, `auth_mode`) |
| `GET / PUT /preferences` | `LearningPreferences` |
| `GET /topics`, `GET /topics/{id}` | `TopicSummary[]`, `TopicDetail` |
| `POST /learning/sessions` | `201 LearningSession` (`{topic_id, settings?}`) |
| `GET /learning/sessions` | `SessionSummary[]` (includes `duration_seconds` and `speaking_seconds`) |
| `GET /learning/sessions/{id}` | `LearningSession`. Ticks first. `recall` includes `timer_held` and `pending_consent`. |
| `POST …/{id}/speech` | `SpeechResult` (rate limited) |
| `POST …/{id}/consent` | `ConsentResult` (`interpreted`, `granted`) |
| `POST …/{id}/pause`, `/resume`, `/complete` | `ActionResult` |
| `GET …/{id}/timeline`, `GET …/{id}/report` | Events; `LearningReport` (includes `speaking_seconds`) |
| `GET /dashboard` | `DashboardResponse` (`stats.minutes_explaining`, `data_source`) |

Errors use the envelope `{"error": {code, message, details?}}`. Status codes: 401 unauthenticated, 404 not found or not yours, 409 `invalid_state`, 422 validation, 429 rate limited, 502 upstream. The full contracts are in [api.md](api.md).

## 6. WebSocket events and payloads

**Client to server:**
- `AUTH {token}`, which must be the first message, within 5 s
- `SPEECH_STARTED` / `SPEECH_ENDED`
- `ASSISTANT_SPEECH_STARTED` / `ASSISTANT_SPEECH_ENDED`
- `TRANSCRIPT {text, is_final}`
- `CONSENT {decision?, utterance?}`
- `PING`, answered with `PONG`

**Server to client:** `READY`, then `SessionEvent {id, type, session_id, occurred_at, payload}` for these types:
- STUDENT_SPEECH_STARTED / _ENDED
- TRANSCRIPT_UPDATED
- RECALL_DETECTED
- STATE_CHANGED
- CONSENT_REQUESTED `{episode_id, attempt, attempt_limit, elapsed_seconds, max_wait_seconds, remaining_seconds, prompt}`
- CONSENT_GRANTED / CONSENT_DENIED `{decision, source}`
- INTERVENTION_STARTED / _COMPLETED `{level 1–4, message}`
- RECALL_TIMEOUT
- MISCONCEPTION_DETECTED
- EVALUATION_UPDATED
- ASSISTANT_MESSAGE `{text, kind, speak}`
- CONCEPT_ADVANCED
- SESSION_PAUSED / _RESUMED / _COMPLETED
- ERROR

**Close codes:** 4401 (unauthenticated), 4404 (not found or not yours), 4400 (malformed). Events can arrive by both REST and WS, so clients deduplicate by `id`.

## 7. Database models and migrations

There are ten tables, each mirrored by a record in `models/records.py`:
- `users`
- `user_preferences`
- `learning_sessions` (includes `paused_seconds`, `paused_at`, `speaking_seconds`, `report`)
- `session_concepts`
- `recall_episodes`
- `intervention_events` (`assistance_requires_consent` check)
- `misconceptions`
- `mastery_records`
- `conversation_messages`
- `session_events`

Every table has RLS enabled. Clients get select-own policies, and update-own on `users` and `user_preferences`. CAIE tables are written only by the backend, using the service role.

`tests/unit/test_schema_consistency.py` keeps the records and CHECK enums in sync with the SQL. **Repositories write `model_dump()` of the whole record:** adding a model field requires a migration.

## 8. Authentication

- **`AUTH_MODE=development`** (the default). Requests with no token, or with the token `development`, are the fixed learner `DEV_USER_ID`. The frontend falls back to this mode when `NEXT_PUBLIC_SUPABASE_*` is unset, and shows a badge. Production refuses it at startup.
- **`AUTH_MODE=supabase`.** `core/security.py::authenticate_token` verifies the JWT with HS256 (`SUPABASE_JWT_SECRET`), or otherwise with JWKS (ES256/RS256, issuer and audience checked). The HS256 path is tested locally. **The JWKS path and the frontend Supabase sign-in are externally unverified.**
- **Ownership.** Every read is scoped by `user_id` (`repo.get_session(session_id, user.id)`).
- **Caveat.** The dev user plus the Supabase database fails the `users → auth.users` FK, so use real auth with the real database.

## 9. Gemini status

**Implemented (Task 6) and locally verified against `MockProvider` and offline SDK doubles; externally unverified against the live Gemini API.**

- `GeminiProvider.generate_structured` uses `response_schema`, a 20 s timeout, and controlled retries (`GEMINI_MAX_RETRIES`, default `1`) on transient 429/5xx/connection errors. Every failure becomes `AIProviderError`.
- `EvaluationEngine` (`AIEvaluator` + `HeuristicEvaluator`) produces `overall_status` (`correct`, `incomplete`, `incorrect`, `uncertain`), quality subscores, misconception intelligence, and advisory Socratic/intervention recommendations.
- `ScaffoldingEngine` implements the 5-level scaffolding model with `delivered_hints` deduplication, and `SessionOrchestrator` now runs `evaluate_teach_back` during `TEACH_BACK` turns (with deterministic fallback), keeping assisted concepts separate from `independent` recall.
- Offline tests: `tests/unit/test_gemini_provider_offline.py` and `tests/unit/test_task6_intelligence.py`. The live test, `tests/live/test_gemini_live.py`, is skipped without a key.

## 10. Supabase status

**Implemented but externally unverified.**

- `SupabaseRepository` talks to PostgREST over httpx. It is tested with `httpx.MockTransport` and has a malformed-UUID guard (a 404, not a 502).
- The migrations parse and match the models, but they have **never been applied** to a real project.
- There are no multi-write transactions.

## 11. Voice input and output

- **Input (browser + optional ElevenLabs Scribe Realtime):** `AudioCapture` → `AdaptiveSpeechVAD` (speech-band + adaptive noise floor) → `SPEECH_STARTED` / `_ENDED` over WebSocket. `FallbackSTTProvider` uses `ElevenLabsRealtimeSTT` (via backend-minted single-use token `POST /api/v1/voice/stt/token`) when configured, falling back seamlessly to `WebSpeechSTT` or typed input.
- **Output (ElevenLabs streaming + browser fallback):** `ManagedAudioPlayback` streams `POST /api/v1/voice/tts` (`ElevenLabsTTS`) when configured, falling back to `BrowserTTS` (`speechSynthesis`). Around playback, `live-session.tsx::markAiSpeaking` sends `ASSISTANT_SPEECH_*`.
- **Echo prevention & interruption:** `AdaptiveSpeechVAD` uses a speaking guard + post-TTS cooldown; learners can interrupt Explanix via barge-in, the "Interrupt & speak" button, or typing, which cancels playback, prevents replay, and releases the CAIE hold.
- **External verification status:** ElevenLabs TTS and Scribe Realtime STT are implemented and tested with `httpx.MockTransport` and `MockTTSProvider`/`MockSTTProvider`, but **not yet verified against the live ElevenLabs API** (no `ELEVENLABS_API_KEY` supplied).

## 12. CAIE state machine and timer ownership

- **States:** LISTENING, THINKING, REQUESTING_CONSENT, WAITING_AGAIN, ASSISTING, TEACH_BACK, PAUSED, COMPLETED. See [state-machine.md](state-machine.md).
- **The server owns the clock.** `SessionOrchestrator.tick()` runs on each 1 s WS tick and on every `GET` of the session.
- **Timing.** T_max = T_interval × (N + 1). Holds (`Hold.LEARNER_SPEAKING`, `Hold.ASSISTANT_SPEAKING`, capped at 120 s) freeze thinking time. Clients only interpolate between snapshots, and never while `timer_held`.
- **Consent.** A bare "yes" grants help only while a request is open; "help me" or an answer request grants in any active state. Gemini never chooses the level.

The full audit and the test map are in [CAIE_VERIFICATION.md](CAIE_VERIFICATION.md).

## 13. Known limitations and unresolved defects

1. Gemini, the Supabase database and Supabase Auth have never run against the real services.
2. The CAIE runtime lives in memory, in a single process. A restart loses open recall episodes. Tabs on the same session share holds.
3. The rate limiter is per process and covers speech only.
4. Supabase writes are not transactional.
5. Scaffolding has four levels plus a teach-back state. Teach-back is not graded, and there is no separate "direct answer" level.
6. Recall detection is heuristic (4 s silence plus phrase patterns). The heuristic evaluator is keyword-based.
7. Browser STT is limited to Chrome and Edge (the audio goes to the browser vendor), and the energy VAD is sensitive to noise.
8. There are no automated browser end-to-end tests; browser checks were manual. The Docker images have not been built.

There are no known unresolved defects in what is implemented.

## 14. Tests available

- **Backend:** 13 files and 204 tests; see [testing.md](testing.md).
  - The CAIE units: `test_caie_state_machine.py` and `test_caie_holds_and_speaking_time.py`.
  - API scenarios: `test_caie_scenarios.py`.
  - The Gemini offline tests, the schema-consistency tests, and the API and WebSocket tests.
- **Frontend:** 8 files and 48 tests: the reducer, preferences, segmented, transcript, consent-card, the VAD, and the lib helpers.

## 15. Commands for local verification

```powershell
powershell -ExecutionPolicy Bypass -File scripts/check.ps1   # everything, stops on first failure
```

Or step by step:

```powershell
cd backend; .venv\Scripts\python -m pytest -q
.venv\Scripts\python -m ruff check app tests; .venv\Scripts\python -m ruff format --check app tests
cd ..\frontend; npm run typecheck; npm run lint; npm test; npm run build
cd ..; backend\.venv\Scripts\python scripts\check_sql.py
cd backend; .venv\Scripts\python -m pytest -m live      # only with GEMINI_API_KEY set
```

To run the app: `uvicorn app.main:app --reload --port 8000` from `backend/`, and `npm run dev` from `frontend/`.

## 16. Environment variables eventually needed

These are names only; the templates are `backend/.env.example` and `frontend/.env.example`.

**Backend (secret values stay here)**
- `ENVIRONMENT=production`
- `CORS_ORIGINS`
- `AUTH_MODE=supabase`
- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY`
- `SUPABASE_JWT_SECRET` (legacy HS256 projects only)
- `GEMINI_API_KEY`
- Optional: `GEMINI_MODEL`, `GEMINI_TIMEOUT_SECONDS`, `RATE_LIMIT_SPEECH_PER_MINUTE`, `LOG_LEVEL`, `LOG_JSON`
- Later: `STT_API_KEY`, `TTS_API_KEY`
- `DATABASE_URL` is declared but unused.

**Frontend (public)**
- `NEXT_PUBLIC_API_URL`
- `NEXT_PUBLIC_SUPABASE_URL`
- `NEXT_PUBLIC_SUPABASE_ANON_KEY`

## 17. Recommended next-phase sequence (planning only)

1. **Supabase persistence.** Apply migrations 001→003 to a dev project and run the advisors. Then switch `DATABASE_BACKEND=supabase` and run a full session. Check every table and the report and dashboard against the in-memory results. Add a live repository test under `tests/live`.
2. **Real authentication and authorization.** Set `AUTH_MODE=supabase` and test sign-up and sign-in on the frontend, the JWKS verification and the trigger that creates `public.users`. Then test cross-user isolation through the API and through RLS with the anon key.
3. **Gemini.** Add the key and run `pytest -m live`. Collect real transcripts and compare the Gemini evaluation with the heuristic one. Tune the `explanation_analysis` and `scaffold` prompts (with version bumps), and measure latency against the timeout.
4. **CAIE and learning intelligence.**
   - Wire in `evaluate_teach_back` (grading the teach-back) and decide whether "direct answer" becomes its own level.
   - Persist the open episode, so a restart can resume it or mark it `superseded`.
   - Scope holds per connection.
5. **Voice intelligence.**
   - Replace the energy VAD with a model VAD.
   - Add server-side streaming STT and TTS behind `engines/listening/listening_engine.py`, so the server becomes authoritative for speech timing.
   - Validate with real microphones and accents.
6. **End-to-end testing and production readiness.**
   - Add Playwright E2E tests for the consent flows, plus CI running `scripts/check.sh`.
   - Add a shared rate limiter and event bus (Redis, or Supabase Realtime) and observability.
   - Build the Docker images, and add transactional writes for multi-row turns.

## Architectural decisions not to change casually

1. **Silence is never consent.** Only `yes` (for an open request), `help_me` and `explicit_answer_request` grant help. The one other path is the learner's timeout setting: `auto_explain` (the default) explains at T_max, logged as `timeout_auto_explain`. The DB check `assistance_requires_consent` backs this up.
2. **The server owns the CAIE clock and state.**
3. **T_max = T_interval × (N + 1)**, with N between 1 and 3 and the interval between 5 and 300 s. The value is mirrored in `frontend/src/constants/learning.ts`.
4. **The AI never decides whether to help, or how much.**
5. **Every AI step has a deterministic fallback,** and `/health` reports which path is active.
6. **Secrets stay on the backend.** Every backend query is filtered by `user_id`.
7. **No audio retention.**
8. **One event contract** for the WS, the timeline and `session_events`, with client deduplication by `id`.
9. **Engines are pure,** and time is injected.
10. **Sample data is always labelled** and never persisted.
