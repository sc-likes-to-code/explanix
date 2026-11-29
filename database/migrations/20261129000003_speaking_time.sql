-- Explanix — learner speaking time
--
-- "Minutes explaining" on the dashboard is the time the learner actually spoke
-- (voice-activity start/end), not how long a session stayed open. The backend
-- accumulates closed speech segments into this column (each segment capped at
-- 120 s, see backend/app/engines/listening/speaking_clock.py).
--
-- Existing rows default to 0: speaking time was never recorded for them, and
-- estimating it from wall-clock duration would reintroduce the inflated figure.

alter table public.learning_sessions
  add column if not exists speaking_seconds double precision not null default 0
    constraint speaking_seconds_non_negative check (speaking_seconds >= 0);
