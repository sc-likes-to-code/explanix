# Architecture

```
 Browser (Next.js)                                   FastAPI backend
 ┌──────────────────────────────────┐   REST /api/v1   ┌──────────────────────────────────────────┐
 │ pages (app router)               │ ───────────────► │ api/v1/routes.py   websocket/learning_ws │
 │ services/api-client.ts           │                  │            │                 │          │
 │ services/learning-socket.ts      │ ◄─── WS events ─ │            ▼                 ▼          │
 │ stores/session-reducer + zustand │                  │   orchestrator/SessionOrchestrator      │
 │ voice: capture → VAD → STT, TTS  │                  │     ├ engines/intervention (CAIE)       │
 └──────────────────────────────────┘                  │     ├ engines/evaluation ─┐             │
        │ Supabase Auth (anon key)                      │     ├ engines/scaffolding ├─► ai/ (Gemini│
        ▼                                               │     ├ engines/misconception│   or none) │
   Supabase Auth ◄──── JWT verification (JWKS/HS256) ── │     ├ engines/mastery     ┘             │
                                                        │     └ event_bus ─► WS subscribers       │
                                                        │   database/Repository                   │
                                                        │     ├ InMemoryRepository (dev/tests)    │
                                                        │     └ SupabaseRepository (PostgREST,    │
                                                        │        service role, user-scoped)       │
                                                        └──────────────────────────────────────────┘
```

## Backend layers

| Layer | Package | Rule |
|---|---|---|
| Transport | `api/`, `websocket/` | Thin. Validate input, authenticate, call the orchestrator or a service. |
| Orchestration | `orchestrator/` | Owns a per-session `SessionRuntime` (with an asyncio lock). Applies engine `Effects`, persists, then publishes events. |
| Domain engines | `engines/*` | Pure logic, with no I/O. The CAIE never calls the AI or the database. |
| AI | `ai/` | The `LLMProvider` protocol, Gemini and Mock providers, versioned prompts, and structured output schemas. |
| Persistence | `database/` | The `Repository` protocol. Every method takes `user_id`, and every query is filtered by it. |
| Services | `services/` | Topics (the JSON knowledge base), preferences, reports, and the dashboard. |
| Core | `core/` | Config (validated at startup), logging, errors, security, rate limiting, and the DI container. |

**Dependency injection.** `core/container.py` builds every object once:

```python
build_container(settings, repo=…, provider=…, clock=…)
```

Tests inject an in-memory repository, a `MockProvider`, and a `FakeClock`. There are no globals and no module-level clients.

**The request flow for one spoken sentence:**

1. The final transcript arrives at `POST /speech` (or a WS `TRANSCRIPT` message).
2. The orchestrator takes the session lock and calls `intervention.transcript()`. The CAIE may open a recall episode, or treat the text as a consent reply.
3. `EvaluationEngine` scores coverage, correctness and misconceptions. It uses Gemini when available and falls back to the deterministic heuristic on any AI error.
4. `_apply_effects` turns CAIE effects into messages. When help was authorised, the scaffold comes from the `ScaffoldingEngine` (Gemini, or the knowledge-base hints).
5. `_commit` persists the session, concepts, episodes, intervention events, messages and events, then publishes to the `EventBus`.
6. The REST response and the WS subscribers both receive the events. The client deduplicates them by id.

## Frontend structure

| Area | Files |
|---|---|
| Routing | `app/page.tsx` (landing) · `(auth)/sign-in`, `sign-up` · `(app)/dashboard`, `learn`, `session/[id]`, `reports`, `reports/[id]`, `settings` |
| Shell | `components/layout/app-shell.tsx`: auth gate, sidebar, mobile tab bar, and a focus mode for live sessions |
| Server state | `hooks/use-api.ts` (fetch with abort and reload) + `services/api-client.ts` |
| Live session state | `stores/session-reducer.ts` (a pure, unit-tested reducer) wrapped by `stores/session-store.ts` (zustand) |
| UI state | Local component state |
| Realtime | `services/learning-socket.ts`: AUTH handshake, reconnect, heartbeat, and an outgoing queue |
| Voice | `services/voice/*` + `hooks/use-voice-input.ts` (see voice-architecture.md) |

Next.js 16 runs with `cacheComponents`. Routes that read request-time data (search params, route params, auth state) render inside `<Suspense>` boundaries. The `(app)` layout wraps the shell, and the `learn`, `session/[id]` and `reports/[id]` pages each have their own boundary.

## Key decisions

- **The server owns the CAIE.** Timers, consent interpretation and state all live on the backend, so a client can't skip the consent step.
- **Deterministic fallbacks.** Every AI-backed step has a non-AI path. The product works, honestly and with lower quality, without a Gemini key, and `/api/v1/health` says which path is active.
- **Events are the contract.** One `SessionEvent` type feeds the WebSocket, the timeline endpoint and the `session_events` table.
- **Service-role writes, RLS reads.** The backend writes with the service role. It is never shipped to the browser, and every query is scoped to the user. RLS lets clients read their own rows only, and CAIE tables are read-only to clients.
- **Audio stays transient.** Audio never leaves the browser through Explanix. Only text is sent to the server.
