-- Explanix — demo seed (development projects only; never run in production).
--
-- Creates preferences for an EXISTING auth user so a demo account starts
-- with sensible settings. Topic knowledge is not stored in the database: it
-- lives in backend/app/knowledge/topics/*.json (see docs/database.md).
--
-- Usage: replace the email, then run in the Supabase SQL editor.

do $$
declare
  demo_user uuid;
begin
  select id into demo_user from auth.users where email = 'demo@explanix.app' limit 1;
  if demo_user is null then
    raise notice 'Demo user not found — sign up as demo@explanix.app first.';
    return;
  end if;

  insert into public.users (id, email, display_name)
  values (demo_user, 'demo@explanix.app', 'Demo Learner')
  on conflict (id) do update set display_name = excluded.display_name;

  insert into public.user_preferences
    (user_id, preferred_language, learning_pace, thinking_interval_seconds, permission_request_limit, timeout_behavior, voice)
  values
    (demo_user, 'en-US', 'balanced', 45, 2, 'continue_waiting',
     '{"tts_enabled": true, "voice_name": null, "speech_rate": 1.0, "spoken_consent_enabled": true}'::jsonb)
  on conflict (user_id) do nothing;
end $$;
