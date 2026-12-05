# CAIE: the Consent-Based Adaptive Intervention Engine

The code lives in `backend/app/engines/intervention/`. Every module is pure Python and has no I/O. The clock is injected, so the whole engine can be tested deterministically (see `tests/unit/test_caie_state_machine.py`).

## Invariants

1. **No assistance without consent, except the learner's own timeout setting.** The only learner decisions that unlock help are `yes`, `help_me` and `explicit_answer_request` (`ConsentDecision.grants_assistance`). The one other path is `timeout_behavior = auto_explain` at T_max, which the learner chose in advance; it is logged as `timeout_auto_explain`, never as a consent decision.
2. **Silence is never consent.** A request that goes unanswered until the next checkpoint is recorded as `CONSENT_DENIED` with `decision: unanswered` and `source: timer`. The database enforces this too: the `assistance_requires_consent` check constraint on `intervention_events` only allows an assistance row whose `decision` is a granting one or the `timeout_auto_explain` marker, which only the timer path writes and the consent API cannot accept.
3. **Bounded asking.** At most `N = permission_request_limit` (1–3) requests are made in one recall episode.
4. **Bounded waiting.** `T_max = T_interval × (N + 1)`. When it is reached, the configured `timeout_behavior` applies: `auto_explain` (default) gives a full explanation, recorded as automatic; `continue_waiting` and `skip_concept` give no help.
5. **The AI can't escalate.** The CAIE chooses the assistance level, and Gemini only words the scaffold. The `recommended_level` in Gemini's output is ignored. `InterventionPolicy.authorize_ai_recommendation` (a clamp) exists but nothing calls it.
6. **A bare "yes" answers only an open request.** A duplicate or late `yes` (double click, retry, second tab) outside `REQUESTING_CONSENT` changes nothing. `help_me` and `explicit_answer_request` grant help in any active state.

## States

| State | Meaning |
|---|---|
| `LISTENING` | The learner is explaining. |
| `THINKING` | A recall episode is open: there was silence after speech, hesitation, or "I forgot". No checkpoint has been reached yet. |
| `REQUESTING_CONSENT` | Explanix has asked whether help is wanted, and is waiting for an answer. |
| `WAITING_AGAIN` | The answer was no, wait, or unanswered. The learner keeps thinking until the next checkpoint. |
| `ASSISTING` | Help was granted, and a scaffold is being produced. |
| `TEACH_BACK` | Help was delivered, and the learner is asked to explain it back. |
| `PAUSED` | The learner paused. Any open recall episode is closed (resolution `paused`). Paused time is excluded from session duration. On resume the state is `LISTENING`, and silence is only counted again after the learner next speaks. |
| `COMPLETED` | Terminal state. |

## Transition table

The table is in `intervention_state.py`. Any transition that isn't listed raises `IllegalTransitionError`.

```
LISTENING          → THINKING, ASSISTING
THINKING           → REQUESTING_CONSENT, LISTENING, ASSISTING
REQUESTING_CONSENT → ASSISTING, WAITING_AGAIN, LISTENING
WAITING_AGAIN      → REQUESTING_CONSENT, LISTENING, ASSISTING
ASSISTING          → TEACH_BACK, LISTENING
TEACH_BACK         → LISTENING, THINKING, ASSISTING
PAUSED             → LISTENING, COMPLETED
every active state → PAUSED, COMPLETED
COMPLETED          → (none)
```

`LISTENING → ASSISTING` is only possible through an **explicit** request, such as "help me" or "just tell me the answer". That request is itself consent.

## Timeline of one recall episode

Example settings: `T_interval = 45 s`, `N = 2`, so `T_max = 135 s`.

```
t=0     recall detected (silence after speech / "um…" / "I forgot")       → THINKING
t=45    checkpoint 1 → CONSENT_REQUESTED (attempt 1/2)                   → REQUESTING_CONSENT
          ├─ "yes" / "help me"            → CONSENT_GRANTED → ASSISTING → scaffold → TEACH_BACK
          ├─ "no" / "wait"                → CONSENT_DENIED (no|wait)    → WAITING_AGAIN
          └─ nothing by t=90              → CONSENT_DENIED (unanswered) → WAITING_AGAIN
t=90    checkpoint 2 → CONSENT_REQUESTED (attempt 2/2)                   → REQUESTING_CONSENT
t=135   T_max → RECALL_TIMEOUT → timeout_behavior:
          auto_explain (default) → delivers full explanation (without recording explicit consent grant) → TEACH_BACK
          continue_waiting       → stay in WAITING_AGAIN; no more requests; "help me" still works
          skip_concept           → concept marked needs_revision; next concept; LISTENING
```

If the learner starts explaining again at any point, the episode closes and the state returns to `LISTENING`.

## Modules

| Module | Responsibility |
|---|---|
| `recall_timer.py` | `RecallTimer`: elapsed time, `requests_due` (capped at N), `next_request_in`, `remaining`, `timed_out` |
| `recall_detector.py` | Turns transcripts and silence into `RecallSignal`s: silence, hesitation, explicit forgetting, help request, answer request |
| `consent_controller.py` | Interprets utterances: yes, no, wait, help_me, explicit answer, unclear. Negations such as "no, don't help" are stripped first, and mixed signals resolve to `unclear`. |
| `intervention_policy.py` | `on_tick`, `on_consent`, progressive `next_level` (Socratic question → hint → partial explanation → full explanation; an explicit answer request goes straight to full), and the AI clamp |
| `intervention_state.py` | The transition table |
| `intervention_service.py` | Per-session coordinator. Its methods return `Effects` (events, an assistance command, skip or pause flags), which the orchestrator applies. |

## Time that does not count

The episode clock starts when the learner's silence starts, so the 4 s detection window is part of the first interval.

`InterventionService` freezes the clock while a **hold** is active:

- `Hold.LEARNER_SPEAKING` comes from `SPEECH_STARTED` / `SPEECH_ENDED`.
- `Hold.ASSISTANT_SPEAKING` comes from `ASSISTANT_SPEECH_STARTED` / `_ENDED`, sent around TTS.

While any hold is active, `tick()` does nothing. On release, the held span is added to the episode's `paused_seconds` and shifts `last_speech_ended_at`, so the remaining thinking time is preserved. A hold expires after `HOLD_CAP_SECONDS = 120`. Pause, complete and WebSocket disconnect release all holds. `recall.timer_held` reports the state.

See [CAIE_VERIFICATION.md](CAIE_VERIFICATION.md) for the full audit, the test map and known limitations.

## Who drives the clock

The server owns the clock. `SessionOrchestrator.tick()` runs:

- every second, for each open WebSocket;
- on every REST read of the session (`GET /learning/sessions/{id}`).

Clients only interpolate countdowns between snapshots, for display. Even if a client freezes or lies, it can't cause help to be given.
