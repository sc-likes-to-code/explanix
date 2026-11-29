-- Explanix — Row Level Security
--
-- The backend uses the service-role key (which bypasses RLS) and scopes
-- every query by user_id itself. These policies are the safety net for any
-- direct access with a user's JWT (e.g. the browser Supabase client):
-- a user can only ever see and change their own rows.
--
-- Write policies are intentionally narrow. CAIE records (recall episodes,
-- intervention events, mastery, events) are written only by the backend, so
-- authenticated users get read-only access to them — a client cannot forge
-- "consent granted" records.

alter table public.users                 enable row level security;
alter table public.user_preferences      enable row level security;
alter table public.learning_sessions     enable row level security;
alter table public.session_concepts      enable row level security;
alter table public.recall_episodes       enable row level security;
alter table public.intervention_events   enable row level security;
alter table public.misconceptions        enable row level security;
alter table public.mastery_records       enable row level security;
alter table public.conversation_messages enable row level security;
alter table public.session_events        enable row level security;

-- users: read and update own profile
create policy "users_select_own" on public.users
  for select to authenticated using ((select auth.uid()) = id);
create policy "users_update_own" on public.users
  for update to authenticated using ((select auth.uid()) = id) with check ((select auth.uid()) = id);

-- user_preferences: full control of own preferences
create policy "prefs_select_own" on public.user_preferences
  for select to authenticated using ((select auth.uid()) = user_id);
create policy "prefs_insert_own" on public.user_preferences
  for insert to authenticated with check ((select auth.uid()) = user_id);
create policy "prefs_update_own" on public.user_preferences
  for update to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);

-- Read-only (owner) access to backend-written learning records
create policy "sessions_select_own" on public.learning_sessions
  for select to authenticated using ((select auth.uid()) = user_id);
create policy "session_concepts_select_own" on public.session_concepts
  for select to authenticated using ((select auth.uid()) = user_id);
create policy "recall_episodes_select_own" on public.recall_episodes
  for select to authenticated using ((select auth.uid()) = user_id);
create policy "intervention_events_select_own" on public.intervention_events
  for select to authenticated using ((select auth.uid()) = user_id);
create policy "misconceptions_select_own" on public.misconceptions
  for select to authenticated using ((select auth.uid()) = user_id);
create policy "mastery_select_own" on public.mastery_records
  for select to authenticated using ((select auth.uid()) = user_id);
create policy "messages_select_own" on public.conversation_messages
  for select to authenticated using ((select auth.uid()) = user_id);
create policy "session_events_select_own" on public.session_events
  for select to authenticated using ((select auth.uid()) = user_id);

-- No policies are granted to the anon role: unauthenticated clients see nothing.
