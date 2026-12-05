# API contract

- **Base URL:** `http://localhost:8000`.
- **Schema:** the OpenAPI schema is at `/openapi.json`, and interactive docs are at `/docs`.
- **TypeScript mirrors:** every type has a mirror in `frontend/src/types/api.ts` and `frontend/src/types/events.ts`. Change both sides together.

## Conventions

- **Auth.** Send `Authorization: Bearer <Supabase access token>`.
  - With `AUTH_MODE=development`, the header is optional. Every request acts as the fixed development learner.
- **Errors.** Every error uses one shape:

  ```json
  { "error": { "code": "invalid_state", "message": "Session is paused", "details": null } }
  ```

  | HTTP | `code` |
  |---|---|
  | 400 | `bad_request` |
  | 401 | `unauthenticated` |
  | 403 | `forbidden` |
  | 404 | `not_found` |
  | 409 | `invalid_state` / `conflict` |
  | 422 | `validation_error` (`details` lists the fields) |
  | 429 | `rate_limited` |
  | 500 | `internal_error` (logged server-side; no internals are returned) |
  | 502 | `upstream_error` (Supabase or Gemini failure; the message is safe to show) |

- **Ownership.** Every session read and write is scoped to the authenticated user. Another user's session returns **404**, never 403, so session ids don't leak.

## Health

| Method | Path | Notes |
|---|---|---|
| GET | `/health` | Liveness: `{status, service, version, environment}` |
| GET | `/api/v1/health` | Adds `database_backend`, `ai_provider`, `ai_model`, `auth_mode`, and `checks`. Each check reports `ok`, `not_configured (…)`, or an error. |

## Auth

| Method | Path | Notes |
|---|---|---|
| POST | `/api/v1/auth/session` | Validates the token and upserts the user row. Returns `{user_id, email, display_name, auth_mode}`. |

## Preferences

| Method | Path | Body / response |
|---|---|---|
| GET | `/api/v1/preferences` | `UserPreferences` |
| PUT | `/api/v1/preferences` | `UserPreferences` in, `UserPreferences` out |

`UserPreferences` fields:

- `learning_pace`: `quick` \| `balanced` \| `patient` \| `custom`.
- `thinking_interval_seconds`: 5–300. Preset paces must use their own interval (15, 45 or 120 seconds); any other value is a 422.
- `permission_request_limit`: 1–3.
- `timeout_behavior`: `auto_explain` (default) \| `continue_waiting` \| `skip_concept`.
- `preferred_language`: a BCP-47 tag such as `en-US`.
- `voice`: `{tts_enabled, voice_name, speech_rate (0.5–2), spoken_consent_enabled}`.
- `max_wait_seconds`: read-only and always computed by the server as `interval × (limit + 1)`. A client-supplied value is ignored.

## Topics

| Method | Path | Notes |
|---|---|---|
| GET | `/api/v1/topics` | `TopicSummary[]`: id, subject, name, description, difficulty, concept_count, estimated_minutes, accent |
| GET | `/api/v1/topics/{id}` | `TopicDetail`: concepts, expected points, misconceptions, example questions |

## Learning sessions

| Method | Path | Body | Response |
|---|---|---|---|
| POST | `/api/v1/learning/sessions` | `{topic_id, settings?}`; when `settings` is omitted, the user's preferences are used | `201 LearningSession` |
| GET | `/api/v1/learning/sessions` | — | `SessionSummary[]`, newest first. Real sessions only, never sample data. |
| GET | `/api/v1/learning/sessions/{id}` | — | `LearningSession`. Ticks the CAIE timers first, so the snapshot is current. |
| POST | `…/{id}/speech` | `{text (1–4000), is_final?, confidence?, language?}` | `SpeechResult` = `{session, events, evaluation}`. Rate limited per user. |
| POST | `…/{id}/consent` | `{decision?, utterance?, source: button\|voice\|text}`; at least one of `decision` or `utterance` | `ConsentResult` = `{session, events, interpreted, granted}` |
| POST | `…/{id}/pause` | — | `ActionResult` = `{session, events}` |
| POST | `…/{id}/resume` | — | `ActionResult` |
| POST | `…/{id}/complete` | — | `ActionResult`. Also builds and persists the report and the mastery records. |
| GET | `…/{id}/timeline` | — | `{session_id, events: SessionEvent[]}` |
| GET | `…/{id}/report` | — | `LearningReport` (provisional while the session is still open) |

**Consent rules.** These are enforced on the server; the client has no say in them.

- `decision` may be `yes`, `no`, `wait`, `help_me`, or `explicit_answer_request`.
- A client may never submit `unanswered` or `unclear`. The server rejects both with a 422.
- An `utterance` is interpreted on the server. Negated requests such as "no, don't help me" are recognised, and mixed signals resolve to `unclear`. Unclear and unanswered never grant help.
- A bare `yes` only answers an **open** request (state `REQUESTING_CONSENT`). A duplicate or late `yes` is a no-op: it returns `granted: false` and no events. `help_me` and `explicit_answer_request` grant help in any active state, because the learner may ask at any time.
- Speech sent to `/speech` while a consent request is open is treated as the answer when it is a recognisable consent reply. Otherwise it is treated as explanation.

**`LearningSession`** carries:

- `state`: the CAIE state.
- `status`: `active` \| `paused` \| `completed`.
- `settings`: the timing snapshot taken when the session was created.
- `concepts[]`: each with completeness, correctness, max_assistance_level, open misconception, and is_current.
- `recall`: the open episode's timer (`elapsed_seconds`, `attempts_made`, `attempt_limit`, `next_request_in_seconds`, `remaining_seconds`, `timed_out`, `timer_held`, `pending_consent`).
  - `timer_held` is true while thinking time is frozen because the learner or Explanix is speaking.
  - `pending_consent` is `{attempt, attempt_limit, prompt, elapsed_at_request}`, sent only while the state is `REQUESTING_CONSENT`, so a refreshed or reconnected client can show the open request again.
- `messages[]`
- `elapsed_seconds`: excludes paused time.

**`SessionSummary`** and **`LearningReport`** also carry `speaking_seconds`, the time the learner actually spent speaking (from `SPEECH_STARTED`/`SPEECH_ENDED`, capped at 120 s per segment). `duration_seconds` is active session time. For an unfinished session it runs to the last activity, not to the current time.

**`LearningReport`** carries:

- Per-concept `outcome`: `independent`, `self_corrected`, `hint_assisted`, `explanation_assisted`, `needs_revision`, or `not_covered`.
- `outcome_counts`.
- `misconceptions[]`, each with `resolved`.
- `interventions`: `{consent_requests, granted, declined (no/wait), unanswered, direct_requests, auto_explanations, assistance_levels}`. `auto_explanations` counts explanations given at T_max by `auto_explain`; they are not included in `granted` or `direct_requests`.
- `conceptual_correctness` and `concept_completeness`.
- `suggested_next`.

## Dashboard

| Method | Path | Notes |
|---|---|---|
| GET | `/api/v1/dashboard` | `DashboardResponse`. `data_source` is `live`, or `sample` when the learner has no history. Every sample item carries `is_sample: true`, and sample data is never persisted. `stats.minutes_explaining` is the sum of `speaking_seconds` ÷ 60, rounded to 0.1. It replaces the old `minutes_learned`, which was wall-clock time. |

## WebSocket `/ws/learning/{session_id}`

1. **Connect.** Within 5 seconds, send `{"type":"AUTH","token":"<access token or null>"}`. The token is never put in the URL.
2. **Ready.** The server replies `{"type":"READY","session_id":…}`. From then on it pushes `SessionEvent`s.
3. **Tick.** The server ticks the session's CAIE timers every second. Checkpoints and timeouts arrive without any client action.

**Close codes**

| Code | Meaning |
|---|---|
| `4401` | Unauthenticated |
| `4404` | Session not found, or not yours |
| `4400` | Malformed first message |

Clients must not retry on these codes. Any other close is retried with capped exponential backoff.

**Client messages**

| `type` | Fields | Effect |
|---|---|---|
| `AUTH` | `token` | Must be the first message |
| `SPEECH_STARTED` / `SPEECH_ENDED` | — | Voice-activity edges. These drive silence detection, hold the thinking-time clock while the learner speaks, and measure speaking time. Duplicate starts are ignored. |
| `ASSISTANT_SPEECH_STARTED` / `ASSISTANT_SPEECH_ENDED` | — | Sent around Explanix's TTS. Thinking time is frozen in between (holds cap at 120 s) and the remaining time is preserved. They are released on pause, complete and disconnect. |
| `TRANSCRIPT` | `text`, `is_final` | Same as POST `/speech` |
| `CONSENT` | `decision?`, `utterance?` | Same as POST `/consent`, with source `voice` or `button` |
| `PING` | — | The server replies `{"type":"PONG"}` |

On disconnect, the server closes any open speaking segment and releases all timer holds. A disconnect is never treated as an answer to a consent request.

Handling errors from client messages comes back as an `ERROR` event (`{code, message}`). The socket stays open.

**Server events.** The envelope is `{id, type, session_id, occurred_at, payload}`.

| Event | Payload |
|---|---|
| `STUDENT_SPEECH_STARTED` / `_ENDED` | `{}` |
| `TRANSCRIPT_UPDATED` | `{message_id, text, is_final, full_transcript_chars}` |
| `RECALL_DETECTED` | `{episode_id, concept_id, signal: silence\|hesitation\|explicit_forgetting\|help_request\|answer_request, confidence}` |
| `STATE_CHANGED` | `{previous, current, reason}` |
| `CONSENT_REQUESTED` | `{episode_id, attempt, attempt_limit, elapsed_seconds, max_wait_seconds, remaining_seconds, prompt}` |
| `CONSENT_GRANTED` / `CONSENT_DENIED` | `{episode_id, decision, source: button\|voice\|text\|timer, utterance}`. `decision=unanswered` means the request timed out. |
| `INTERVENTION_STARTED` / `_COMPLETED` | `{episode_id, concept_id, level: 1–4, message}` |
| `RECALL_TIMEOUT` | `{episode_id, behavior, elapsed_seconds}` |
| `MISCONCEPTION_DETECTED` | `{misconception_id, concept_id, statement, correction, evidence}` |
| `EVALUATION_UPDATED` | `ExplanationEvaluation` (`source: gemini\|heuristic`) |
| `ASSISTANT_MESSAGE` | `{message_id, text, kind: consent_request\|scaffold\|teach_back_prompt\|feedback\|system, speak}` |
| `CONCEPT_ADVANCED` | `{previous, current, skipped?}` |
| `SESSION_PAUSED` / `_RESUMED` / `_COMPLETED` | `{}` |
| `ERROR` | `{code, message}` |

The same event can arrive twice: once in a REST response and once over the socket. Clients must deduplicate by `id`; the frontend reducer does this.
