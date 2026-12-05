# Explanix — Learn by Teaching

Explanix is a voice-first learning companion. You explain a concept out loud, in your own words. Explanix listens for what you understand, notices what is missing or mistaken, and **only helps when you say so**.

The core of the product is the **Consent-Based Adaptive Intervention Engine (CAIE)**. When you pause to think, Explanix waits. After a thinking interval it *asks* whether a hint would help. It asks at most *N* times, and silence is never treated as a "yes". If you stay quiet until T_max, your timeout setting decides what happens: by default Explanix explains the concept automatically (you can choose to keep listening, or to move on and revisit it, instead).

```
T_max = T_interval × (N + 1)        e.g. 45 s × (2 + 1) = 135 s
```

## Product philosophy

- **Retrieval before rescue.** Struggling to recall something is part of learning. The engine protects that effort instead of interrupting it.
- **Consent, not timers.** Before T_max a timer can only open the door to *asking*; help needs a yes: "yes", "help me", or an explicit request for the answer. The one exception is the timeout setting you choose: by default, "Explain automatically" gives a full explanation at T_max, recorded in your report as automatic, never as your request.
- **Silence means "not yet".** An unanswered request is recorded as `unanswered`. It is never treated as permission.
- **Smallest useful help.** Help escalates step by step: Socratic question, then hint, then partial explanation, then full explanation. Anything you've learned with help, you then teach back.
- **Honest data.** Sample dashboards are labelled as sample data. Integrations that aren't configured are reported as unconfigured, never faked.

## Technology stack

| Layer | Stack |
|---|---|
| Frontend | Next.js 16 (App Router, Cache Components), React 19, TypeScript (strict), Tailwind CSS v4, shadcn/ui (Radix), Motion (Framer Motion), Lucide, Zustand |
| Backend | FastAPI, Pydantic v2, pydantic-settings, Uvicorn, httpx, PyJWT |
| AI | Google Gemini via `google-genai` (knowledge-grounded evaluation, misconception intelligence, 5-level scaffolding, teach-back grading, with deterministic fallbacks). Runs on the backend only. |
| Data / auth | Supabase Postgres + Auth, with SQL migrations and row-level security on every table |
| Realtime | WebSocket `/ws/learning/{session_id}` carrying typed events |
| Voice | `AdaptiveSpeechVAD`, ElevenLabs TTS streaming + Scribe Realtime STT (with `WebSpeechSTT` & `speechSynthesis` fallbacks), all behind provider interfaces |

## Repository structure

```
explanix/
├── frontend/            Next.js app (UI, API client, voice layer, live session store)
│   └── src/
│       ├── app/         routes: / · sign-in · sign-up · dashboard · learn · session/[id] · reports · reports/[id] · settings
│       ├── components/  ui/ (design system) · landing/ · layout/ · learning/ · intervention/ · voice/ · dashboard/ · reports/
│       ├── services/    api-client · learning-socket · voice/ (VAD, STT, TTS, capture)
│       ├── stores/      session reducer (pure) + zustand store
│       ├── constants/ hooks/ lib/ types/
├── backend/             FastAPI service
│   ├── app/
│   │   ├── api/ websocket/          REST v1 + WebSocket
│   │   ├── engines/intervention/    CAIE: state machine, timer, consent, recall detector, policy, service
│   │   ├── engines/{evaluation,misconception,scaffolding,mastery,listening}/
│   │   ├── ai/                      Gemini provider, prompts, structured schemas, reasoning service
│   │   ├── orchestrator/            session orchestrator, runtime, event bus
│   │   ├── database/                repository protocol: in-memory + Supabase (PostgREST)
│   │   ├── knowledge/topics/        Photosynthesis · Newton's Laws · Binary Search
│   │   └── core/ schemas/ models/ services/
│   └── tests/                       unit · api · websocket · live (Gemini, skipped without a key)
├── database/            migrations/ (schema · RLS · speaking time) · seeds/
├── docs/                architecture, API, database, state machine, design system, AI, voice, setup, testing, handoff
├── scripts/             check.ps1 / check.sh (all validation) · check_sql.py
├── docker-compose.yml
└── .env.example         points to backend/.env.example and frontend/.env.example
```

## Prerequisites

- Python 3.12+ (developed and tested on 3.14)
- Node.js 20.9+ (developed and tested on 24)
- Optional: a Supabase project (auth + database), a Gemini API key, and Docker

## Installation

```powershell
# backend
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
copy .env.example .env

# frontend
cd ..\frontend
npm install
copy .env.example .env.local
```

On macOS or Linux, use `.venv/bin/python` and `cp`.

## Running the backend

```powershell
cd backend
.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```

- `GET http://localhost:8000/api/v1/health` reports which integrations are live.
- The OpenAPI docs are at `http://localhost:8000/docs`.

## Running the frontend

```powershell
cd frontend
npm run dev
```

Open http://localhost:3000. If Supabase isn't configured, sign-in offers a clearly labelled **development mode**.

## Environment configuration

Each app has its own env file. Every variable is documented inline in its template.

| File | Holds |
|---|---|
| `backend/.env` | `AUTH_MODE`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWT_SECRET`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `CORS_ORIGINS`, … **All secrets live here.** |
| `frontend/.env.local` | `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`. **Public values only.** |

With nothing configured, everything still runs:

- **Auth:** development auth, using one fixed local learner.
- **Database:** an in-memory store.
- **Evaluation:** deterministic keyword evaluation and knowledge-base hints instead of Gemini.

`ENVIRONMENT=production` refuses development auth, the memory database, and wildcard CORS.

To use Supabase, apply `database/migrations/*.sql` in order. See [docs/database.md](docs/database.md).

## Testing

```powershell
powershell -ExecutionPolicy Bypass -File scripts/check.ps1   # everything
```

Or run each piece separately:

```powershell
cd backend; .venv\Scripts\python -m pytest -q; .venv\Scripts\python -m ruff check app tests
cd frontend; npm run typecheck; npm run lint; npm test; npm run build
python scripts/check_sql.py
```

The live Gemini test only runs when `GEMINI_API_KEY` is set (`pytest -m live`). See [docs/testing.md](docs/testing.md).

## Verification status

- **Verified locally,** with no credentials, in development auth, on the in-memory DB, with the heuristic evaluator: the backend tests, the frontend tests, the typecheck, lint, the production build and the SQL parse. Browser checks were run on desktop and at 375 px.
- **Implemented but not yet run against the live services:** Gemini, the Supabase database, and Supabase Auth.

The details are in [docs/IMPLEMENTATION_AUDIT.md](docs/IMPLEMENTATION_AUDIT.md), and the consent-engine audit is in [docs/CAIE_VERIFICATION.md](docs/CAIE_VERIFICATION.md).

"Minutes explaining" on the dashboard is the learner's actual speaking time (`speaking_seconds`). Time spent listening to Explanix, thinking, or with the tab idle is not counted. Thinking time is also paused while Explanix or the learner is speaking.

## Development roadmap

1. Connect a Supabase project: apply the migrations, set the keys, and switch `AUTH_MODE=supabase`.
2. Add a Gemini key and run the live test. Then tune the prompts against real transcripts.
3. Replace browser STT and TTS with server-side streaming providers. The interfaces already exist.
4. Replace the energy VAD with a model-based VAD, such as Silero.
5. Add more topics and an authoring workflow for the knowledge base.
6. Add spaced-repetition scheduling from `mastery_records`.

See [docs/ANTIGRAVITY_HANDOFF.md](docs/ANTIGRAVITY_HANDOFF.md) for the full handoff.
