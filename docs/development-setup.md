# Development setup

## 1. Install

```powershell
git clone https://github.com/sc-likes-to-code/explanix.git
cd explanix

cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
copy .env.example .env

cd ..\frontend
npm install
copy .env.example .env.local
```

## 2. Run

Use two terminals:

```powershell
cd backend
.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```

```powershell
cd frontend
npm run dev
```

Open http://localhost:3000 (or http://localhost:3001 when running via Docker Compose, which maps `3001:3000` and loads `CORS_ORIGINS` from `backend/.env`).

- If port 3000 is taken, Next picks another port. Add that origin to `CORS_ORIGINS` in `backend/.env`.
- With Docker running, you can instead use `docker compose up --build`. (The compose file and Dockerfiles have not been built in this repository's validation.)

## 3. Modes

| Configured | Behaviour |
|---|---|
| Nothing | Dev auth (one fixed learner, labelled "Dev mode" in the UI), an in-memory DB (lost on restart), and heuristic evaluation with knowledge-base hints |
| `GEMINI_API_KEY` | Gemini analysis and scaffolds. Any error falls back to the heuristic. |
| `SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY` | Persistent Postgres through PostgREST. Apply the migrations first. |
| `AUTH_MODE=supabase` + frontend `NEXT_PUBLIC_SUPABASE_*` | Real sign-in and sign-up. The backend verifies JWTs through JWKS, or `SUPABASE_JWT_SECRET` for legacy HS256 projects. |

`GET /api/v1/health` always tells you which mode each integration is in.

## 4. Supabase checklist

1. Create a project. Copy the URL, the anon key and the service-role key.
2. Run `database/migrations/*.sql` in order (see `docs/database.md`).
3. Backend `.env`: set `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` and `AUTH_MODE=supabase`.
4. Frontend `.env.local`: set `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY`. Never put the service-role key here.
5. In Auth settings, configure email confirmation and the site URL (`http://localhost:3000`).

## 5. Conventions

- **Backend.** Ruff with a line length of 130, Python ≥ 3.11 syntax, and typed Pydantic models at every boundary. Engines must stay free of I/O.
- **Frontend.** TypeScript strict, ESLint (Next + React Compiler rules), and the `@/` import alias.
  - Server state goes through `useApi`. Live session state goes through the reducer and store.
  - Shared types live in `src/types`, and mirror the backend schemas.
- **Contracts.** When you change a backend schema or event, update `frontend/src/types/*` and `docs/api.md` in the same change.
- **Next.js 16.** Read `frontend/AGENTS.md`. Request-time hooks (`useSearchParams`, `useParams`, `usePathname`) must render inside `<Suspense>`, because Cache Components are enabled.
- **Signed-in pages.** Every page under `app/(app)/` is a thin server component that exports `instant = false` and renders a client view from `components/`. Auth resolves in the browser, so these pages can't navigate instantly, and each page segment is validated separately. Without the export, the dev overlay reports "Could not validate that a segment… has instant navigation". `instant` can't be exported from a `"use client"` file.
