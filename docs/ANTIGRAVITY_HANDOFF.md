# Explanix: handoff to Antigravity

**State on 2026-11-29.** The foundation MVP is implemented, and all automated checks pass:

- backend: 132 passed, 1 live test skipped;
- frontend: typecheck, lint and 27 tests pass, and the production build succeeds;
- SQL: parses cleanly.

The app runs end to end locally with **no external credentials**, in development auth mode with the in-memory DB and the heuristic evaluator. Gemini and Supabase are implemented but have **not** been run against the live services.

---

## 1. Completed functionality

**Product**
- **Landing page** (`/`): hero with a live product preview, introduction, how it works, features, an interactive CAIE explainer, methodology, differentiation, final call to action, and footer.
- **Auth:**
  - sign-in and sign-up with Supabase Auth;
  - an honest development mode when Supabase isn't configured;
  - protected routes that redirect with `?next=`, with open-redirect protection;
  - loading and error states.
- **Dashboard.** Greeting, continue-session card, stats, recent sessions, mastery rings, revision suggestions, and topic cards. Sample data is labelled.
- **Learning setup** (`/learn`):
  - topic selection;
  - pace presets (Quick 15 s, Balanced 45 s, Patient 120 s, Custom 5–300 s);
  - permission limit (1, 2 or 3);
  - timeout behaviour;
  - a live explanation of T_max.
- **Active learning interface** (`/session/[id]`):
  - voice orb, state headline, live transcript, recall meter, and concept progress;
  - misconception notices, pause, resume and end;
  - text-to-speech, and a typed fallback;
  - a WebSocket connection indicator.
- **Consent interface.** A consent card with equal-weight Yes and No buttons, the attempt count, remaining thinking time, and a spoken-consent hint.
- **Reports.**
  - The list (`/reports`).
  - The detail view (`/reports/[id]`): outcome distribution, correctness and completeness, per-concept covered and missing points, misconceptions (open or corrected), intervention counts (requests, yes, no/wait, unanswered, direct), and a suggested next session.
- **Settings.** Pace, interval, limit, timeout, language, TTS on or off, voice, rate and spoken consent, with validation and a save bar.

**Backend**
- The CAIE, complete and deterministic. See `docs/state-machine.md`.
- The session orchestrator, with per-session locking and a persist-then-publish commit.
- Engines: evaluation (Gemini or heuristic), misconception, scaffolding (four levels, with KB fallback), and mastery classification.
- 3 knowledge-base topics: Photosynthesis, Newton's Laws, and Binary Search.
- REST v1 and the WebSocket with typed events. Config validation, JSON logging, a uniform error shape, and rate limiting on speech.
- Supabase JWT verification (JWKS, or HS256), and a Supabase repository through PostgREST with user-scoped queries.
- SQL migrations for 10 tables with RLS, and a demo seed.

## 2. Existing architecture

See `docs/architecture.md`. In brief:

- Next.js 16 talks to FastAPI over REST (commands and snapshots) and a WebSocket (pushed events and server ticks).
- FastAPI layers: transport, then orchestrator, then pure engines, then the `Repository` and `LLMProvider` protocols.
- All objects are wired once in `core/container.py`.

## 3. Implemented components

**Frontend `components/`**
- **ui/** (design system): button, card, segmented, input, label, select, switch, slider, tabs, tooltip, dialog, badge, progress, separator, sonner, feedback, reveal, brand.
- **voice/**: voice-orb (`VoiceOrb`, `Waveform`).
- **learning/**: state-indicator, transcript, concept-progress, timing-settings, learn-setup, live-session.
- **intervention/**: consent-card.
- **dashboard/**: dashboard-parts.
- **reports/**: report-view.
- **landing/**: site-nav, hero, caie-explainer, sections.
- **layout/**: providers, auth-provider, auth-form, app-shell.

**Frontend services and hooks**
- `services/`: api-client, learning-socket, and `voice/` (audio-capture, energy-vad, web-speech-stt, browser-tts).
- `hooks/`: use-api, use-voice-input.
- `stores/`: session-reducer, session-store.

**Backend**
- `engines/intervention/*`: the CAIE modules.
- `engines/{evaluation,misconception,scaffolding,mastery,listening}`.
- `ai/*`.
- `orchestrator/*`.
- `services/*`.
- `database/*`.
- `api/v1/routes.py` and `websocket/learning_ws.py`.

## 4. API contracts

See `docs/api.md`: every REST endpoint, the error shape, the WebSocket handshake, close codes, client messages, and every event payload. The TypeScript mirrors are in `frontend/src/types/api.ts` and `events.ts`.

## 5. Database structure

See `docs/database.md`. The tables are:

- `users`
- `user_preferences`
- `learning_sessions`
- `session_concepts`
- `recall_episodes`
- `intervention_events`, with an `assistance_requires_consent` check
- `misconceptions`
- `mastery_records`
- `conversation_messages`
- `session_events`

RLS gives clients read access to their own rows. CAIE tables are written only by the backend.

## 6. Existing abstractions

| Abstraction | Where | Implementations |
|---|---|---|
| `Repository` | `backend/app/database/repository.py` | `InMemoryRepository`, `SupabaseRepository` |
| `LLMProvider` | `backend/app/ai/provider.py` | `GeminiProvider`, `MockProvider` |
| `ReasoningService` | `backend/app/ai/reasoning_service.py` | Prompt, schema and provider calls |
| Clock injection | `build_container(clock=…)` | Real UTC clock, `FakeClock` in tests |
| `EventBus` | `backend/app/orchestrator/event_bus.py` | In-process pub/sub (single instance) |
| Backend STT, TTS and VAD protocols | `backend/app/engines/listening/listening_engine.py` | **Not yet implemented** server-side |
| Frontend `VoiceActivityDetector`, `SpeechToTextProvider`, `TextToSpeechProvider` | `frontend/src/services/voice/types.ts` | `EnergyVAD`, `WebSpeechSTT`, `BrowserTTS` |
| Session reducer | `frontend/src/stores/session-reducer.ts` | Pure function, with dedupe by event id |

## 7. Environment variables

The full lists are in `backend/.env.example` and `frontend/.env.example`.

- **Backend:**
  - `ENVIRONMENT`, `LOG_LEVEL`, `LOG_JSON`, `CORS_ORIGINS`
  - `AUTH_MODE`, `SUPABASE_JWT_SECRET`
  - `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `DATABASE_BACKEND`
  - `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_TIMEOUT_SECONDS`, `AI_PROVIDER`
  - `STT_API_KEY`, `TTS_API_KEY` (reserved)
  - `RATE_LIMIT_SPEECH_PER_MINUTE`
- **Frontend:** `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`.

## 8. Known limitations

- **Gemini and Supabase haven't been tested live.** No credentials were available. The code paths are unit-tested with explicit doubles. Run `pytest -m live` once a key exists, and apply the migrations to a development project.
- **Migrations are only syntax-checked** (pglast). They haven't been executed against Postgres, and the RLS policies haven't been exercised.
- **In-memory runtime state.**
  - Session runtimes and the `EventBus` live in one process.
  - Several API replicas would need sticky sessions or a shared bus, such as Redis or Supabase Realtime.
  - The rate limiter is per process as well.
- **Browser STT.**
  - Chrome and Edge only; it falls back to typing elsewhere.
  - Audio goes to the browser vendor's speech service (disclosed in the UI).
  - The energy VAD is noise-sensitive.
- **The CAIE clock runs while Explanix speaks.** This is noticeable only with very short custom intervals. See `docs/voice-architecture.md`.
- **The heuristic evaluator is keyword-based.** It can miss paraphrases. Gemini is the intended evaluator.
- **Teach-back.** Teach-back answers are evaluated like normal explanations. `ReasoningService.evaluate_teach_back` and `analyze_recall_context` exist but are not yet wired in.
- **Docker.** The Dockerfiles and `docker-compose.yml` have not been built; the Docker daemon wasn't available.
- **No end-to-end browser tests.** A manual end-to-end pass was done. Playwright tests are not included.

## 9. Unfinished functionality

- Wire `evaluate_teach_back` into the `TEACH_BACK` state, and `analyze_recall_context` into hint selection.
- Exclude AI-speaking time from the CAIE episode clock (`AI_SPEECH_STARTED/ENDED` client messages).
- Server-side streaming STT and TTS behind the existing backend protocols. Then make the server the authority for speech timing.
- Spaced-repetition scheduling from `mastery_records`. Today, revision recommendations come from the latest outcomes.
- A topic authoring workflow and more topics. Currently the knowledge base is JSON in `backend/app/knowledge/topics`.
- Account features: password reset, profile editing, and data export and deletion.
- Playwright end-to-end tests, and CI (GitHub Actions running `scripts/check.sh`).

## 10. Recommended implementation order

1. **Credentials and validation.** Create a Supabase dev project, apply the migrations, switch to `AUTH_MODE=supabase`, and run the full flow. Add a Gemini key and run `pytest -m live`.
2. **CI.** Add a GitHub Actions workflow that runs `scripts/check.sh` and the SQL check.
3. **Prompt tuning.** Collect real transcripts, then tune `explanation_analysis` and `scaffold`, bumping the prompt versions.
4. **Teach-back evaluation** and **AI-speech-aware timing**.
5. **Voice upgrade.** Model VAD first, then server STT and TTS.
6. **Horizontal scaling.** A shared event bus and a shared rate limiter.
7. Spaced repetition, more topics, and account features.

## 11. Files to inspect first

1. `backend/app/engines/intervention/intervention_service.py`: the CAIE coordinator.
2. `backend/app/engines/intervention/intervention_state.py`: the transition table.
3. `backend/app/orchestrator/session_orchestrator.py`: how everything is applied and persisted.
4. `backend/app/schemas/events.py` and `frontend/src/types/events.ts`: the event contract.
5. `backend/app/core/container.py` and `backend/app/core/config.py`: wiring and modes.
6. `frontend/src/components/learning/live-session.tsx`: the live client.
7. `frontend/src/stores/session-reducer.ts`: client state semantics.
8. `database/migrations/*.sql`.
9. `tests/unit/test_caie_state_machine.py`: the executable specification of the CAIE.

## 12. Architectural decisions that must not be changed casually

1. **Silence is never consent.**
   - Only `yes`, `help_me` and `explicit_answer_request` grant help.
   - Clients may not submit `unanswered` or `unclear`.
   - The DB check `assistance_requires_consent` backs this up.
2. **The server owns the CAIE clock and state.** Clients display state; they never decide it.
3. **T_max = T_interval × (N + 1)**, with N between 1 and 3 and the interval between 5 and 300 s. Presets are fixed at 15, 45 and 120 s. The value is mirrored in `constants/learning.ts` and must match.
4. **The AI never decides whether to help.** It only shapes help that the learner has already authorised, clamped by `authorize_ai_recommendation`.
5. **Every AI step has a deterministic fallback,** and `/api/v1/health` reports honestly which path is active.
6. **Secrets stay on the backend.**
   - The service-role key and the Gemini key are never exposed through `NEXT_PUBLIC_*`.
   - Backend queries are always filtered by `user_id`.
   - Client-writable tables are limited to `users` and `user_preferences`.
7. **No audio retention.** Only text reaches the server. There is no audio storage anywhere.
8. **One event contract** feeds the WS, the timeline and `session_events`. Events are deduplicated by `id` on the client.
9. **Engines are pure.** No I/O inside `engines/`. Time is injected.
10. **Sample data is always labelled** (`data_source: sample` and `is_sample`) and never persisted.
