# Explanix: implementation audit

**Date:** 2026-11-29. **Scope:** Gemini, Supabase (database, auth, RLS), backend and frontend architecture, environment and security.

**Method:** I read the code and ran the automated checks. I checked each claim against the code, a test or a run in the local browser.

**No external credentials were available.** Nothing in this audit was run against the live Gemini API or a live Supabase project. Anything that depends on those services is marked *externally unverified*.

## Status labels

| Label | Meaning |
|---|---|
| **Implemented and locally verified** | The code exists, and a local test or browser run exercises it. |
| **Implemented but externally unverified** | The code exists and is tested against a test double, but has never talked to the real service. |
| **Partially implemented** | Some of the intended behaviour exists, with a stated gap. |
| **Mocked / development-only** | It works only through a stand-in, such as dev auth, the in-memory database or the heuristic evaluator. |
| **Missing** | Not implemented. |
| **Defective** | Implemented but wrong. Defects fixed during this audit are listed with their fix. |

## 1. Status table

### Gemini (AI)

| Item | Status | Evidence / notes |
|---|---|---|
| `GeminiProvider` structured JSON calls (`google-genai`, `response_schema`, system prompt, temperature 0.2, timeout) | Implemented but externally unverified | `tests/unit/test_gemini_provider_offline.py`: the real provider with a dummy key and a fake SDK call. |
| Response parsing (SDK `parsed`, JSON text, code fences, schema validation) | Implemented and locally verified | Offline tests, including four malformed outputs. |
| Error mapping: timeout, `APIError` (incl. 429/5xx), any other exception → `AIProviderError` | Implemented and locally verified | **Was defective**: non-`APIError` exceptions (DNS, connection) escaped the provider and bypassed the fallbacks. Fixed in `app/ai/provider.py`, with a regression test. |
| Retry / backoff | Missing (deliberate) | A retry inside a live conversation would stall the learner, so the deterministic fallback is used instead. Documented in code. |
| Explanation evaluation via Gemini, with heuristic fallback | Implemented but externally unverified (fallback locally verified) | `EvaluationEngine(primary=AIEvaluator)`. The fallback is tested with a failing provider. |
| Knowledge-base guard (unknown concept, point or misconception ids from the model are discarded) | Implemented and locally verified | `test_gemini_output_with_unknown_ids_is_discarded` |
| Scaffold wording via Gemini, with knowledge-base fallback | Implemented but externally unverified (fallback locally verified) | The CAIE chooses the level. Gemini's `recommended_level` is ignored (tested). |
| `analyze_recall_context`, `evaluate_teach_back` (ReasoningService) | Partially implemented | Prompts and schemas exist, but nothing calls them. Recall detection is deterministic, and teach-back is not quality-graded. |
| Provider selection (`AI_PROVIDER` auto-detect, `GEMINI_API_KEY` required for `gemini`) | Implemented and locally verified | `test_provider_selection_from_settings` |
| Live Gemini test | Implemented but externally unverified | `tests/live/test_gemini_live.py` is skipped when there is no `GEMINI_API_KEY`. |
| `MockProvider` | Mocked / development-only | An explicit test double. With no key, the API runs the heuristic evaluator and knowledge-base scaffolds, and `/api/v1/health` reports this. |

### Supabase: database

| Item | Status | Evidence / notes |
|---|---|---|
| Migrations 001 (schema), 002 (RLS) and 003 (`speaking_seconds`) parse | Implemented and locally verified | `scripts/check_sql.py` (the pglast PostgreSQL parser). This checks syntax only: the migrations have never been applied to a real database. |
| Record models ↔ table columns | Implemented and locally verified | New `tests/unit/test_schema_consistency.py`: every field of each record has a column, because repositories write `model_dump()` of the whole record. |
| Enum values ↔ CHECK constraints | Implemented and locally verified | Same test: session status and state, signal, decision, source (plus `timer`), outcome and role. |
| `SupabaseRepository` (PostgREST over httpx, service-role key, every read filtered on `user_id`) | Implemented but externally unverified | `httpx.MockTransport` tests check URL, filters, headers and that errors are safe (no upstream body is returned). |
| Malformed (non-UUID) session id | Implemented and locally verified | **Was defective**: PostgREST returns 400 for a bad UUID, which surfaced as a 502. `get_session` now returns `None`, so the API answers 404. Tested. |
| In-memory repository | Mocked / development-only | The default with no credentials. Data is lost on restart, and production rejects it at startup. |
| Transactions across multiple writes | Missing | Each write is its own HTTP request. A failure partway through a turn can leave partial rows. Acceptable for the MVP; see §5. |
| `public.users` row creation | Implemented but externally unverified | The `on_auth_user_created` trigger, plus a backend `upsert_user`. |
| Dev auth combined with the Supabase database | Partially implemented | `public.users.id` references `auth.users`. The fixed dev user (`DEV_USER_ID`) does not exist there, so its writes would fail the FK. Use real Supabase Auth with the Supabase database. |

### Supabase: auth and authorization

| Item | Status | Evidence / notes |
|---|---|---|
| JWT verification: HS256 with `SUPABASE_JWT_SECRET`, otherwise JWKS (ES256/RS256), `aud=authenticated`, issuer, `exp`/`sub` required | HS256 locally verified; JWKS externally unverified | `test_supabase_hs256_token_verified`. The JWKS path has no local test against real keys. |
| Missing or invalid token → 401 in supabase mode | Implemented and locally verified | `test_supabase_mode_requires_token` |
| WebSocket auth (first message `AUTH` within 5 s, close 4401/4404) | Implemented and locally verified | `tests/api/test_websocket.py`. The token never goes in the URL. |
| Ownership: every session read is scoped by `user_id` | Implemented and locally verified | `test_session_ownership_enforced`. The orchestrator and report service both call `repo.get_session(session_id, user.id)`. |
| Frontend sign-in and sign-up (Supabase Auth, anon key) | Implemented but externally unverified | `auth-provider.tsx` and `lib/supabase.ts`. Never run against a real project. |
| Protected routes with `?next=` and open-redirect protection | Implemented and locally verified | Exercised in dev mode. |
| Development auth (a fixed learner, no token) | Mocked / development-only | Rejected at startup when `ENVIRONMENT=production` (tested). The UI shows a persistent "Development mode" badge. |
| RLS: enabled on all 10 tables; select-own policies; users/preferences update-own | Implemented but externally unverified | `20261129000002_row_level_security.sql`. Session data has no insert or update policies for `authenticated`, by design: only the backend writes, using the service role. |

### Backend architecture

| Item | Status | Evidence / notes |
|---|---|---|
| FastAPI app, versioned REST `/api/v1`, uniform error envelope | Implemented and locally verified | `tests/api/test_api.py` |
| WebSocket `/ws/learning/{id}` (1 s ticks, snapshot on connect, PING/PONG, speech activity, assistant speech) | Implemented and locally verified | API tests and a browser run |
| SessionOrchestrator and the CAIE `InterventionService` (pure, injected clock) | Implemented and locally verified | See `docs/CAIE_VERIFICATION.md`. |
| Runtime state (open recall episode, holds, speaking clock) | Partially implemented | Held in process memory. After a restart, the session reloads from the database, but an open episode and its timers are lost. One process only: there is no shared runtime for horizontal scaling. |
| Rate limiting (speech, per user, REST and WS) | Partially implemented | In-memory and per process. Not shared across instances, and other endpoints are not limited. |
| Speaking time (`speaking_seconds`, from speech start/end, capped at 120 s per segment) | Implemented and locally verified | `test_caie_holds_and_speaking_time.py` and `test_speaking_time_api.py` |
| Server-side STT/TTS (`STT_API_KEY`, `TTS_API_KEY`) | Missing | Reserved settings, not read anywhere. |

### Frontend architecture

| Item | Status | Evidence / notes |
|---|---|---|
| Next.js 16 app router, typed API client, zustand session store with a pure, event-deduplicating reducer | Implemented and locally verified | Vitest suites, `tsc` and lint |
| Live session over WebSocket, with REST fallback for typed turns | Implemented and locally verified | Browser runs on desktop and at 375 px |
| Voice: Web Speech API STT and `speechSynthesis` TTS | Implemented and locally verified (Chrome) | Browser-dependent. See the voice notes in §4. |
| Landing, dashboard, learn setup, session, reports and settings pages | Implemented and locally verified | Production build; browser runs |

## 2. Architecture overview

```
Browser (Next.js, NEXT_PUBLIC_* only)
  ├─ Supabase Auth (anon key) ──► access token (JWT)
  ├─ REST  /api/v1/*          ──► FastAPI ─┐
  └─ WS    /ws/learning/{id}  ──► FastAPI ─┤  Authorization: Bearer <JWT>  /  WS {"type":"AUTH"}
                                           ▼
                     SessionOrchestrator (per-session runtime, in memory)
                       ├─ InterventionService (CAIE: state machine, timers, consent)
                       ├─ ConsentController (deterministic utterance interpretation)
                       ├─ EvaluationEngine ─► AIEvaluator (Gemini) │ heuristic fallback
                       ├─ ScaffoldingEngine ─► Gemini wording       │ knowledge-base fallback
                       └─ Repository ─► SupabaseRepository (PostgREST, service role) │ InMemoryRepository
```

The LLM never decides whether to help or at what level. It only evaluates explanations and words the scaffolds. Consent and timing are deterministic.

## 3. Development-mode behaviour (no credentials)

With `backend/.env` and `frontend/.env.local` empty:

- **Auth:** `AUTH_MODE=development`. Every request is the fixed learner `DEV_USER_ID`, and the frontend shows a "Development mode" badge.
- **Database:** in memory. Data is lost when the backend restarts. Sessions a browser still holds then return 404, and the console errors seen after a restart come from this, not from a bug.
- **AI:** the heuristic evaluator and knowledge-base scaffolds. `/api/v1/health` reports `ai_provider` and `database_backend` truthfully.
- **Dashboard:** sample data is labelled `is_sample`.

## 4. Production gaps

1. **Gemini has never been called with a real key.** The prompt quality, latency and the JSON-schema features of the chosen model (`gemini-2.5-flash`) are unverified.
2. **The migrations have never been applied to a real Supabase project.** RLS, the auth trigger and the FKs are unverified.
3. **Supabase Auth sign-in, sign-up and the JWKS verification path are unverified.**
4. **The CAIE runtime is single-process.** A restart drops open recall episodes, and the system cannot scale horizontally without a shared runtime store.
5. **Rate limiting is per process.** It is not shared and covers only speech.
6. **No multi-write transactions** (see §1).
7. **Voice depends on the browser.** Web Speech STT is reliable in Chrome and Edge, and Chrome sends the audio to Google's speech service. The backend never receives audio, which satisfies "audio processed transiently". Server-side STT/TTS is not built.
8. **No observability** beyond structured logs: no metrics, tracing or error reporting.

## 5. Security review

| Area | Finding | Severity |
|---|---|---|
| Secrets | Only `.env.example` files are tracked, and `.gitignore` excludes `.env` and `.env.*`. The service-role key and the Gemini key are read only by the backend. The frontend reads only `NEXT_PUBLIC_*` values (`lib/env.ts`). | OK |
| Service-role key | Bypasses RLS. This is mitigated by explicit `user_id` filters on every query (tested) and by never returning or logging the key. Error logs include up to 300 characters of the PostgREST error body, which can contain row values. | Low |
| Dev auth in production | Refused at startup, and so are the memory database and wildcard CORS. | OK |
| CORS | An explicit origin list with credentials; methods GET/POST/PUT/OPTIONS; headers Authorization and Content-Type. | OK |
| WebSocket | Token in the first message, not the URL. Origin is not checked, which is acceptable because auth uses a bearer token, not cookies. In dev mode, any local page can open a socket as the dev learner. | Low (dev only) |
| Error leakage | Unhandled exceptions return a generic 500. Upstream errors return generic messages. Validation errors return field paths, messages and types, never the input values. | OK |
| Input validation | Pydantic limits: speech 4000 characters, consent utterance 500, topic id 80. The database CHECKs mirror the limits. | OK |
| Prompt injection | Learner text reaches Gemini, but outputs are schema-validated, ids are filtered against the knowledge base, and the model cannot change CAIE decisions. Displayed scaffold text is model-written. | Low |
| Abuse | Speech is rate-limited per user, per process. Session creation and report endpoints have no limit. | Medium (before public launch) |
| API docs | `/docs` is disabled in production. | OK |

## 6. Environment-variable inventory (names only)

**Backend (`backend/.env`, secrets live here only)**

| Variable | Purpose | Required |
|---|---|---|
| `ENVIRONMENT` | development / staging / production | No (default development) |
| `LOG_LEVEL`, `LOG_JSON` | Logging | No |
| `CORS_ORIGINS` | Comma-separated allowed origins | In production |
| `AUTH_MODE` | development / supabase | supabase in production |
| `SUPABASE_JWT_SECRET` | Legacy HS256 verification. **Secret.** | Only for HS256 projects |
| `SUPABASE_URL` | Project URL (also used for JWKS) | For the Supabase database and auth |
| `SUPABASE_SERVICE_ROLE_KEY` | PostgREST access. **Secret; backend only.** | For the Supabase database |
| `DATABASE_BACKEND` | memory / supabase (auto-detected) | No |
| `DATABASE_URL` | Declared in settings, unused | No |
| `GEMINI_API_KEY` | Gemini. **Secret; backend only.** | For AI |
| `GEMINI_MODEL`, `GEMINI_TIMEOUT_SECONDS` | Model and timeout | No |
| `AI_PROVIDER` | gemini / mock (auto-detected) | No |
| `STT_API_KEY`, `TTS_API_KEY` | Reserved, unused | No |
| `RATE_LIMIT_SPEECH_PER_MINUTE` | Speech limit per user | No (default 60) |
| `DEV_USER_ID`, `DEV_USER_EMAIL`, `DEV_USER_NAME` | The dev-mode learner | No |

**Frontend (`frontend/.env.local`, public only)**

| Variable | Purpose |
|---|---|
| `NEXT_PUBLIC_API_URL` | Backend base URL (REST and WebSocket) |
| `NEXT_PUBLIC_SUPABASE_URL` | Supabase project URL |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Anon or publishable key (public by design) |

## 7. Recommended integration order

1. **Supabase project and migrations.** Apply 001→003 (`supabase db push`), then confirm RLS is enabled, the auth trigger creates a `public.users` row, and the CHECKs accept what the app writes. Run the advisors.
2. **Supabase Auth on the frontend and backend.** Set `AUTH_MODE=supabase`, sign up and sign in, and confirm the JWKS verification path and the 401 behaviour.
3. **Supabase database backend.** Set the service-role key and run a full session, then confirm the rows, the report and the dashboard. Check that a second user cannot read the first user's data, through both the API and RLS with the anon key.
4. **Gemini.** Set the key, run `tests/live`, then run real sessions. Compare the Gemini and heuristic evaluations, and measure latency against the 20 s timeout.
5. **Hardening before launch:** a shared rate limiter, runtime persistence or a sticky single instance, observability, and transactional writes where partial turns matter.
