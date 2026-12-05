# Database

The target is Supabase Postgres. The migrations live in `database/migrations/` and are applied in filename order:

| File | Contents |
|---|---|
| `20261129000001_initial_schema.sql` | Tables, constraints, indexes, `updated_at` triggers, and the `on_auth_user_created` trigger that creates a `public.users` row |
| `20261129000002_row_level_security.sql` | RLS enabled on every table, plus the policies |
| `20261129000003_speaking_time.sql` | `learning_sessions.speaking_seconds` (double, ≥ 0, default 0): the learner's speaking time |
| `seeds/seed_demo.sql` | Optional demo rows. Read the file header before running it. |

**Verification status.**

- Every file parses with the real PostgreSQL parser (`python scripts/check_sql.py`, via pglast).
- `backend/tests/unit/test_schema_consistency.py` checks that every Pydantic record field has a column, and that every enum value is allowed by the matching CHECK constraint. They have **not** been applied to a live database in this repository's validation. Apply them to a development project first.

## Applying the migrations

```powershell
# Supabase CLI, linked project
supabase link --project-ref <ref>
supabase db push   # after copying the files into supabase/migrations/, or:
psql "$DATABASE_URL" -f database/migrations/20261129000001_initial_schema.sql
psql "$DATABASE_URL" -f database/migrations/20261129000002_row_level_security.sql
psql "$DATABASE_URL" -f database/migrations/20261129000003_speaking_time.sql
```

Then set `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` in `backend/.env`. The backend switches to `DATABASE_BACKEND=supabase` automatically.

## Tables

| Table | Purpose | Key constraints |
|---|---|---|
| `users` | Profile, 1:1 with `auth.users` | PK references `auth.users(id)` on delete cascade |
| `user_preferences` | Pace, interval, limit, timeout, language, voice | Interval 5–300; limit 1–3; `pace_interval_consistent` (a preset pace must use its interval) |
| `learning_sessions` | One teaching session | `status`, `state`, a settings snapshot, `paused_seconds`, a `report` jsonb |
| `session_concepts` | Per-concept progress in a session | unique (session, concept); completeness and correctness in 0–1 |
| `recall_episodes` | One "thinking" episode | Attempts ≤ limit; `resolution` |
| `intervention_events` | The CAIE audit log: requests, decisions, assistance | **`assistance_requires_consent`**: an assistance row must carry a granting decision, or `timeout_auto_explain` for an automatic explanation at T_max |
| `misconceptions` | Detected misconceptions and how they were resolved | `resolved_with_assistance` |
| `mastery_records` | Per-user, per-concept latest outcome and score | unique (user, topic, concept) |
| `conversation_messages` | The transcript, as text only | `role` is `student`, `assistant` or `system` |
| `session_events` | Every `SessionEvent` (the timeline) | Indexed by (session, occurred_at) |

**No audio is stored anywhere.** There is no audio column, bucket or table.

`intervention_events.episode_id` deliberately has no foreign key. Events and episodes are written in the same commit but in separate requests, so the column is indexed instead.

## Row-level security

- RLS is **enabled on every table**. The `anon` role has no policies, so it sees nothing.
- `authenticated` users can `select` their own rows (`user_id = auth.uid()`) in every table.
- Users can `update` their own `users` row, and `insert` or `update` their own `user_preferences`.
- The CAIE tables (`learning_sessions`, `session_concepts`, `recall_episodes`, `intervention_events`, `misconceptions`, `mastery_records`, `conversation_messages`, `session_events`) are **read-only to clients**. Only the backend writes them, using the service role. A client therefore can't forge a consent record.

## Backend access

`backend/app/database/supabase_repository.py` talks to PostgREST over httpx:

- It authenticates with the service-role key.
- Every read and write filters on `user_id`. This is defence in depth, because the service role bypasses RLS.
- Upserts use `on_conflict`, so retries are idempotent.
- Failures are logged and raised as a safe `UpstreamError`; raw responses are never returned to clients.

`InMemoryRepository` implements the same protocol for development and tests.
