-- Explanix — initial schema
-- Apply with the Supabase CLI (`supabase db push`) or paste into the SQL editor.
-- Enumerated values mirror backend/app/schemas/enums.py and frontend/src/types/api.ts.

create extension if not exists "pgcrypto";

-- ---------------------------------------------------------------------------
-- Helpers
-- ---------------------------------------------------------------------------
create or replace function public.set_updated_at()
returns trigger language plpgsql as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

-- ---------------------------------------------------------------------------
-- 1. users — public profile mirror of auth.users
-- ---------------------------------------------------------------------------
create table public.users (
  id            uuid primary key references auth.users (id) on delete cascade,
  email         text,
  display_name  text check (display_name is null or char_length(display_name) <= 120),
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now()
);

-- Create the profile row automatically when someone signs up.
create or replace function public.handle_new_user()
returns trigger language plpgsql security definer set search_path = public as $$
begin
  insert into public.users (id, email, display_name)
  values (new.id, new.email, coalesce(new.raw_user_meta_data ->> 'full_name', new.raw_user_meta_data ->> 'name'))
  on conflict (id) do nothing;
  return new;
end;
$$;

create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();

-- ---------------------------------------------------------------------------
-- 2. user_preferences
-- ---------------------------------------------------------------------------
create table public.user_preferences (
  user_id                    uuid primary key references public.users (id) on delete cascade,
  preferred_language         text not null default 'en-US' check (preferred_language ~ '^[a-z]{2,3}(-[A-Z]{2})?$'),
  learning_pace              text not null default 'balanced' check (learning_pace in ('quick', 'balanced', 'patient', 'custom')),
  thinking_interval_seconds  integer not null default 45 check (thinking_interval_seconds between 5 and 300),
  permission_request_limit   smallint not null default 2 check (permission_request_limit between 1 and 3),
  timeout_behavior           text not null default 'continue_waiting'
                               check (timeout_behavior in ('continue_waiting', 'skip_concept', 'pause_session')),
  voice                      jsonb not null default '{}'::jsonb,
  updated_at                 timestamptz not null default now(),
  -- Preset paces have fixed intervals (T_interval); only 'custom' is free.
  constraint pace_interval_consistent check (
    (learning_pace = 'quick' and thinking_interval_seconds = 15) or
    (learning_pace = 'balanced' and thinking_interval_seconds = 45) or
    (learning_pace = 'patient' and thinking_interval_seconds = 120) or
    (learning_pace = 'custom')
  )
);

-- ---------------------------------------------------------------------------
-- 3. learning_sessions
-- ---------------------------------------------------------------------------
create table public.learning_sessions (
  id                         uuid primary key default gen_random_uuid(),
  user_id                    uuid not null references public.users (id) on delete cascade,
  topic_id                   text not null check (char_length(topic_id) <= 80),
  status                     text not null default 'active' check (status in ('active', 'paused', 'completed')),
  state                      text not null default 'LISTENING' check (state in (
                               'LISTENING', 'THINKING', 'REQUESTING_CONSENT', 'WAITING_AGAIN',
                               'ASSISTING', 'TEACH_BACK', 'PAUSED', 'COMPLETED')),
  -- Timing settings are snapshotted per session so later preference changes
  -- never alter how a past session is interpreted.
  learning_pace              text not null check (learning_pace in ('quick', 'balanced', 'patient', 'custom')),
  thinking_interval_seconds  integer not null check (thinking_interval_seconds between 5 and 300),
  permission_request_limit   smallint not null check (permission_request_limit between 1 and 3),
  timeout_behavior           text not null check (timeout_behavior in ('continue_waiting', 'skip_concept', 'pause_session')),
  current_concept_id         text,
  paused_seconds             double precision not null default 0 check (paused_seconds >= 0),
  paused_at                  timestamptz,
  started_at                 timestamptz not null default now(),
  ended_at                   timestamptz,
  report                     jsonb,
  created_at                 timestamptz not null default now(),
  updated_at                 timestamptz not null default now(),
  constraint ended_after_start check (ended_at is null or ended_at >= started_at),
  constraint completed_has_end check (status <> 'completed' or ended_at is not null)
);
create index learning_sessions_user_started_idx on public.learning_sessions (user_id, started_at desc);

-- ---------------------------------------------------------------------------
-- 4. session_concepts — per-session progress on each concept
-- ---------------------------------------------------------------------------
create table public.session_concepts (
  id                    uuid primary key default gen_random_uuid(),
  session_id            uuid not null references public.learning_sessions (id) on delete cascade,
  user_id               uuid not null references public.users (id) on delete cascade,
  concept_id            text not null,
  completeness          real not null default 0 check (completeness between 0 and 1),
  correctness           real not null default 1 check (correctness between 0 and 1),
  covered_point_ids     text[] not null default '{}',
  max_assistance_level  smallint check (max_assistance_level between 1 and 4),
  skipped               boolean not null default false,
  outcome               text check (outcome in ('independent', 'hint_assisted', 'self_corrected',
                          'explanation_assisted', 'needs_revision', 'not_covered')),
  updated_at            timestamptz not null default now(),
  unique (session_id, concept_id)
);
create index session_concepts_user_idx on public.session_concepts (user_id);

-- ---------------------------------------------------------------------------
-- 5. recall_episodes — one per detected recall difficulty (CAIE)
-- ---------------------------------------------------------------------------
create table public.recall_episodes (
  id                         uuid primary key,
  session_id                 uuid not null references public.learning_sessions (id) on delete cascade,
  user_id                    uuid not null references public.users (id) on delete cascade,
  concept_id                 text,
  signal                     text not null check (signal in ('silence', 'hesitation', 'explicit_forgetting', 'help_request', 'answer_request')),
  started_at                 timestamptz not null,
  attempts_made              smallint not null default 0 check (attempts_made between 0 and 3),
  max_assistance_level       smallint check (max_assistance_level between 1 and 4),
  resolution                 text check (resolution in ('self_recovered', 'assisted', 'skipped', 'paused', 'completed', 'superseded')),
  resolved_at                timestamptz,
  thinking_interval_seconds  integer not null check (thinking_interval_seconds between 5 and 300),
  permission_request_limit   smallint not null check (permission_request_limit between 1 and 3),
  constraint attempts_within_limit check (attempts_made <= permission_request_limit)
);
create index recall_episodes_session_idx on public.recall_episodes (session_id, started_at);
create index recall_episodes_user_idx on public.recall_episodes (user_id);

-- ---------------------------------------------------------------------------
-- 6. intervention_events — consent requests, answers, assistance, timeouts
-- ---------------------------------------------------------------------------
create table public.intervention_events (
  id                uuid primary key default gen_random_uuid(),
  session_id        uuid not null references public.learning_sessions (id) on delete cascade,
  user_id           uuid not null references public.users (id) on delete cascade,
  -- Not a foreign key: intervention events are written as they happen, and the
  -- episode row is upserted at the end of the same backend operation.
  episode_id        uuid,
  kind              text not null check (kind in ('consent_requested', 'consent_granted', 'consent_denied', 'assistance', 'timeout')),
  decision          text check (decision in ('yes', 'no', 'wait', 'help_me', 'explicit_answer_request', 'unanswered', 'unclear')),
  source            text check (source in ('button', 'voice', 'text', 'timer')),
  assistance_level  smallint check (assistance_level between 1 and 4),
  attempt           smallint check (attempt between 1 and 3),
  message           text check (message is null or char_length(message) <= 4000),
  occurred_at       timestamptz not null default now(),
  -- Invariant: assistance is only ever recorded with a granting decision.
  constraint assistance_requires_consent check (
    kind <> 'assistance' or decision in ('yes', 'help_me', 'explicit_answer_request')
  )
);
create index intervention_events_session_idx on public.intervention_events (session_id, occurred_at);
create index intervention_events_user_idx on public.intervention_events (user_id);
create index intervention_events_episode_idx on public.intervention_events (episode_id);

-- ---------------------------------------------------------------------------
-- 7. misconceptions — detected in a session, possibly later resolved
-- ---------------------------------------------------------------------------
create table public.misconceptions (
  id                        uuid primary key default gen_random_uuid(),
  session_id                uuid not null references public.learning_sessions (id) on delete cascade,
  user_id                   uuid not null references public.users (id) on delete cascade,
  concept_id                text not null,
  misconception_key         text not null,
  evidence                  text not null check (char_length(evidence) <= 500),
  detected_at               timestamptz not null default now(),
  resolved_at               timestamptz,
  resolved_with_assistance  boolean,
  unique (session_id, misconception_key)
);
create index misconceptions_user_idx on public.misconceptions (user_id);

-- ---------------------------------------------------------------------------
-- 8. mastery_records — rolling per-user mastery per concept
-- ---------------------------------------------------------------------------
create table public.mastery_records (
  id               uuid primary key default gen_random_uuid(),
  user_id          uuid not null references public.users (id) on delete cascade,
  topic_id         text not null,
  concept_id       text not null,
  mastery          real not null check (mastery between 0 and 1),
  last_outcome     text not null check (last_outcome in ('independent', 'hint_assisted', 'self_corrected',
                     'explanation_assisted', 'needs_revision', 'not_covered')),
  sessions_count   integer not null default 1 check (sessions_count >= 1),
  last_session_id  uuid references public.learning_sessions (id) on delete set null,
  updated_at       timestamptz not null default now(),
  unique (user_id, topic_id, concept_id)
);
create index mastery_records_last_session_idx on public.mastery_records (last_session_id);

-- ---------------------------------------------------------------------------
-- 9. conversation_messages — transcripts (text only; audio is never stored)
-- ---------------------------------------------------------------------------
create table public.conversation_messages (
  id          uuid primary key default gen_random_uuid(),
  session_id  uuid not null references public.learning_sessions (id) on delete cascade,
  user_id     uuid not null references public.users (id) on delete cascade,
  role        text not null check (role in ('student', 'assistant', 'system')),
  text        text not null check (char_length(text) between 1 and 8000),
  kind        text,
  created_at  timestamptz not null default now()
);
create index conversation_messages_session_idx on public.conversation_messages (session_id, created_at);
create index conversation_messages_user_idx on public.conversation_messages (user_id);

-- ---------------------------------------------------------------------------
-- 10. session_events — append-only event log backing the timeline endpoint
-- ---------------------------------------------------------------------------
create table public.session_events (
  id           uuid primary key,
  session_id   uuid not null references public.learning_sessions (id) on delete cascade,
  user_id      uuid not null references public.users (id) on delete cascade,
  type         text not null,
  payload      jsonb not null default '{}'::jsonb,
  occurred_at  timestamptz not null default now()
);
create index session_events_session_idx on public.session_events (session_id, occurred_at);
create index session_events_user_idx on public.session_events (user_id);

-- ---------------------------------------------------------------------------
-- updated_at triggers
-- ---------------------------------------------------------------------------
create trigger users_updated_at before update on public.users for each row execute function public.set_updated_at();
create trigger user_preferences_updated_at before update on public.user_preferences for each row execute function public.set_updated_at();
create trigger learning_sessions_updated_at before update on public.learning_sessions for each row execute function public.set_updated_at();
create trigger session_concepts_updated_at before update on public.session_concepts for each row execute function public.set_updated_at();
create trigger mastery_records_updated_at before update on public.mastery_records for each row execute function public.set_updated_at();
