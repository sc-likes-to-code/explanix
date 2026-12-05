-- Explanix — record automatic explanations honestly
--
-- When T_max passes and the learner's "When the time is up" setting is
-- "explain automatically", the backend gives a full explanation. That help was
-- not asked for, so it is no longer logged as `explicit_answer_request`; it is
-- logged as `timeout_auto_explain`, and reports count it separately.
--
-- `assistance_requires_consent` keeps its meaning for everything else: an
-- assistance row carries either a granting consent decision or the explicit
-- `timeout_auto_explain` marker, which only the backend's timer path writes.

alter table public.intervention_events
  drop constraint if exists intervention_events_decision_check;

alter table public.intervention_events
  add constraint intervention_events_decision_check check (
    decision in ('yes', 'no', 'wait', 'help_me', 'explicit_answer_request', 'unanswered', 'unclear', 'timeout_auto_explain')
  );

alter table public.intervention_events
  drop constraint if exists assistance_requires_consent;

alter table public.intervention_events
  add constraint assistance_requires_consent check (
    kind <> 'assistance' or decision in ('yes', 'help_me', 'explicit_answer_request', 'timeout_auto_explain')
  );
