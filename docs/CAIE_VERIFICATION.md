# CAIE verification: the Consent-based Adaptive Intervention Engine

**Date:** 2026-11-29. This is a code-level and test-level audit of the backend, which is authoritative for consent, timers, request limits and authorization.

**Code:**
- `backend/app/engines/intervention/`: `intervention_service.py`, `intervention_state.py`, `intervention_policy.py`, `consent_controller.py`, `recall_detector.py` and `recall_timer.py`.
- `backend/app/orchestrator/session_orchestrator.py`.

**Result:** the consent rules hold against real backend state transitions, with one defect found and fixed (§8). The scaffolding is four assistance levels plus a teach-back *state*, not five graded levels (§5).

## 1. State machine

The states are LISTENING, THINKING, REQUESTING_CONSENT, WAITING_AGAIN, ASSISTING, TEACH_BACK, PAUSED and COMPLETED. The transition table lives in `intervention_state.py` (`TRANSITIONS`). Every move goes through `transition()`, which raises `IllegalTransitionError` for anything not in the table.

| From | Allowed to | Trigger |
|---|---|---|
| LISTENING | THINKING, ASSISTING | Silence ≥ 4 s or a hesitation phrase; an explicit help request |
| THINKING | REQUESTING_CONSENT, LISTENING, ASSISTING | Interval elapsed; learner resumes; explicit request |
| REQUESTING_CONSENT | ASSISTING, WAITING_AGAIN, LISTENING | Yes/help; no/wait/unclear/unanswered; learner resumes |
| WAITING_AGAIN | REQUESTING_CONSENT, LISTENING, ASSISTING | Next interval (if attempts remain); resumes; explicit request |
| ASSISTING | TEACH_BACK, LISTENING | Scaffold delivered; learner speaks over it |
| TEACH_BACK | LISTENING, THINKING, ASSISTING | Learner re-explains; stalls again; asks for more help |
| PAUSED | LISTENING | Resume |
| COMPLETED | (none) | Terminal |

Every active state can also go to PAUSED and COMPLETED, and PAUSED can go to COMPLETED.

**Invalid inputs are handled safely.** Speech, consent and assistant-speech signals are ignored while the session is PAUSED or COMPLETED. The REST API returns 409 `invalid_state` for speech or consent on a paused or completed session. A "no" with no open request changes nothing.

**The AI never controls state.** `ScaffoldingEngine` receives the level the CAIE chose, and Gemini's `recommended_level` is ignored (`test_scaffold_level_is_decided_by_caie_not_gemini`). Consent utterances are interpreted by the deterministic `ConsentController`, never by the LLM. `InterventionPolicy.authorize_ai_recommendation` exists but nothing calls it.

## 2. Timer behaviour

The policy is **T_max = T_interval × (N + 1)**. `RecallTimer` checks this at each interval, and `test_request_count_and_timeout_match_formula` covers (15,1), (15,2), (45,2) and (120,3): exactly N requests, and a timeout at T_max.

| Pace | T_interval | N = 1 | N = 2 | N = 3 |
|---|---|---|---|---|
| Quick | 15 s | 30 s | 45 s | 60 s |
| Balanced | 45 s | 90 s | 135 s | 180 s |
| Patient | 120 s | 240 s | 360 s | 480 s |
| Custom | 5–300 s | ×2 | ×3 | ×4 |

Validation: presets must match their interval, custom must be 5–300 s and N must be 1–3, in both Pydantic and the database CHECKs.

**When the clock starts.** The episode clock starts when the learner's silence starts (`last_speech_ended_at`), so the 4 s detection window counts toward the first interval. The first request comes 15 s after the learner stopped (Quick), not 19 s.

**Time that is not thinking time.** This was added in Task 1 (`Hold` in `intervention_service.py`):
- **Explanix speaking.** The client sends `ASSISTANT_SPEECH_STARTED` / `_ENDED` around TTS, which places an `ASSISTANT_SPEAKING` hold. While any hold is active, `tick()` does nothing. On release, the held span is added to the episode's `paused_seconds` and shifts `last_speech_ended_at`, so the remaining time is preserved exactly. Verified in a real browser: the timer stood at 20.3 s through about 6 s of TTS, then resumed.
- **The learner speaking.** `SPEECH_STARTED` places a `LEARNER_SPEAKING` hold.
- **Safety.** A hold expires after `HOLD_CAP_SECONDS = 120`, so a lost "ended" signal cannot freeze time forever. Pause, complete and WebSocket disconnect release all holds.

**Countdown display.** The snapshot sends `elapsed_seconds`, `next_request_in_seconds`, `remaining_seconds`, `max_wait_seconds` and `timer_held`. The frontend interpolates between snapshots only when nothing is held, and re-syncs every 4 s during recall. The displayed countdown therefore follows the server, and the server decides when to intervene.

## 3. Consent rules

| Rule | How it is enforced | Test(s) |
|---|---|---|
| 1. Silence is never consent | `tick()` only ever produces CONSENT_REQUESTED or RECALL_TIMEOUT | `test_silence_is_never_consent` (200 s of silence) |
| 2. Timeout is never explicit consent | Unanswered requests are recorded as `CONSENT_DENIED (unanswered)`. Timeout behaviour is `auto_explain` (default), `continue_waiting`, or `skip_concept`. `auto_explain` delivers explanation without recording `CONSENT_GRANTED`. | `test_timeout_skip_concept`, `test_unanswered_requests_and_timeout_never_assist`, `test_help_me_during_open_consent_counts_only_as_direct_request` |
| 3. An unanswered request never authorizes | Recorded as `UNANSWERED`; the state moves to WAITING_AGAIN | `test_silence_is_never_consent`, `test_report_separates_declined_from_unanswered` |
| 4. NO never authorizes | NO, WAIT and UNCLEAR → WAITING_AGAIN | `test_non_granting_decisions_never_assist`, `test_spoken_no_keeps_waiting` |
| 5. YES authorizes the requested help | **Only while a request is open** (fixed, §8) | `test_granting_decisions_assist`, `test_yes_without_open_request_grants_nothing`, `test_duplicate_yes_does_not_grant_twice` |
| 6. "Help me" / "tell me" may authorize | HELP_ME and EXPLICIT_ANSWER_REQUEST are honoured in any active state, typed, spoken or mid-explanation | `test_spontaneous_help_request_in_speech_grants`, `test_explicit_requests_grant_without_open_request`, `test_explicit_help_after_assistance_is_honoured` |
| 7. Request limit is respected | `attempts_made` never exceeds N (also a database CHECK) | `test_request_count_and_timeout_match_formula` |
| 8. No interruptions after the limit | After N requests the engine waits silently until T_max, then applies the timeout behaviour | Same, plus `test_unanswered_requests_and_timeout_never_assist` |
| 9. The learner stays in control | Resuming speech closes the episode as `self_recovered`; pause, complete and explicit requests are always available | `test_learner_recovering_closes_episode`, `test_learner_resumes_speaking_before_authorization` |

Consent utterances are parsed deterministically. Negated help ("I don't need help") is not consent, and mixed signals are UNCLEAR, which never grants (`test_consent_controller.py`).

## 4. Event lifecycle

These server events (`SessionEventType`) are part of the contract, and all are emitted:

- STUDENT_SPEECH_STARTED / _ENDED
- TRANSCRIPT_UPDATED
- RECALL_DETECTED
- CONSENT_REQUESTED
- CONSENT_GRANTED / _DENIED
- INTERVENTION_STARTED / _COMPLETED
- MISCONCEPTION_DETECTED
- SESSION_PAUSED / _RESUMED / _COMPLETED

The engine also emits STATE_CHANGED, RECALL_TIMEOUT, EVALUATION_UPDATED, ASSISTANT_MESSAGE, CONCEPT_ADVANCED and ERROR.

A typical assisted episode:

```
STUDENT_SPEECH_ENDED → RECALL_DETECTED (THINKING) → CONSENT_REQUESTED (attempt 1)
  → CONSENT_DENIED / unanswered (WAITING_AGAIN) → CONSENT_REQUESTED (attempt 2)
  → CONSENT_GRANTED → INTERVENTION_STARTED (ASSISTING) → ASSISTANT_MESSAGE
  → INTERVENTION_COMPLETED (TEACH_BACK) → TRANSCRIPT_UPDATED → STATE_CHANGED (LISTENING)
```

| Concern | Behaviour | Status |
|---|---|---|
| Duplicate events | Every event has a UUID. The frontend reducer drops ids it has already seen. Duplicate client signals are ignored: a repeated speech start, a speech end without a start, repeated assistant-speech signals, a repeated yes (fixed) and a repeated no (fixed, so the "take your time" message is no longer repeated and re-spoken). | Locally verified |
| Ordering | All mutations for a session run under `runtime.lock`. Out-of-order client signals are no-ops (an end without a start, or speech while paused). | Locally verified |
| Disconnect | `client_disconnected` closes the open speaking segment and releases every hold. A disconnect is never an answer to an open request. | `test_websocket_disconnect_during_request_neither_grants_nor_loses_it` |
| Reconnect / refresh | The snapshot on connect, or `GET /sessions/{id}`, carries `recall.pending_consent` (attempt, limit, prompt and elapsed time at the request), so the consent card comes back. The frontend restores it when the state is REQUESTING_CONSENT. | `test_refresh_restores_pending_consent`, plus reducer tests |
| Timer cleanup | Pause and complete close the speaking segment and clear holds. Paused time is excluded from the episode. Once a session is completed, every input is ignored. | `test_pause_resume_and_complete`, `test_complete_while_requesting_consent` |
| Interrupted speech output | If TTS is cancelled or never reports its end, `toggleTts`, pause and complete send ASSISTANT_SPEECH_ENDED; disconnect releases holds; a 120 s cap applies. | `test_interrupted_or_duplicate_assistant_speech_signals_are_safe`, `test_stale_hold_is_released_after_cap` |

## 5. Scaffolding status

The spec asks for five levels: recall clue, contextual hint, direct answer, explanation, teach-back. The implementation has **four assistance levels plus a teach-back state**:

| Spec level | Implementation | Status |
|---|---|---|
| 1. Recall clue | `AssistanceLevel.SOCRATIC_QUESTION` (1): a question from the knowledge base | Implemented |
| 2. Contextual hint | `HINT` (2) | Implemented |
| 3. Direct answer | `PARTIAL_EXPLANATION` (3): the missing fact plus a prompt to connect it | Implemented, but it is a *partial* answer, not a standalone "direct answer" level |
| 4. Explanation | `FULL_EXPLANATION` (4): definition plus essential facts | Implemented |
| 5. Teach-back | The `TEACH_BACK` *state* after every assistance. The learner's next explanation returns to LISTENING. | Partially implemented: the learner's teach-back is not graded (`ReasoningService.evaluate_teach_back` exists but nothing calls it). It is evaluated only as ordinary explanation coverage. |

**Progression is application logic.** `InterventionPolicy.next_level` steps through 1→2→3→4 on each grant within an episode.

**No early reveal.** The first grant is always level 1. Only an explicit answer request ("just tell me the answer") jumps to level 4, which is the learner's choice. A learner can ask for more direct help at any time with "help me" (`test_progressive_scaffolding_levels_escalate`).

**Recording.** Each grant is stored as an `intervention_events` row with `kind=assistance`, its level and the consent decision. The database constraint `assistance_requires_consent` enforces that assistance is tied to consent. Reports count the levels per concept and separate declined from unanswered requests.

## 6. Test coverage for the 18 required scenarios

| # | Scenario | Test(s) |
|---|---|---|
| 1 | Silent through the first interval | `test_silence_opens_episode_and_requests_consent_at_interval` |
| 2 | First request unanswered | `test_silence_is_never_consent`, `test_report_separates_declined_from_unanswered` |
| 3 | Explicit deny | `test_no_continues_waiting_then_asks_again`, `test_spoken_no_keeps_waiting` |
| 4 | Explicit accept | `test_granting_decisions_assist[YES]`, `test_full_session_flow` |
| 5 | "Help me" | `test_granting_decisions_assist[HELP_ME]`, `test_spontaneous_help_request_in_speech_grants` |
| 6 | Direct answer request | `test_granting_decisions_assist[EXPLICIT_ANSWER_REQUEST]`, `test_explicit_requests_grant_without_open_request` |
| 7 | Request limit reached | `test_request_count_and_timeout_match_formula` (×4) |
| 8 | Timeout without consent | `test_unanswered_requests_and_timeout_never_assist`, `test_timeout_skip_concept` |
| 9 | Learner resumes before authorization | `test_learner_recovering_closes_episode`, `test_learner_resumes_speaking_before_authorization` |
| 10 | Explanix speaks during the timer | `test_assistant_speech_freezes_recall_timer_and_preserves_remaining`, `test_no_consent_request_while_explanix_is_speaking` |
| 11 | Explanix stops and the timer resumes correctly | Same, plus `test_consent_prompt_speech_does_not_consume_next_interval` |
| 12 | Pause and resume | `test_pause_resume_and_complete`, `test_pause_during_request_freezes_and_resume_restarts_cleanly` |
| 13 | WS disconnect during a request | `test_websocket_disconnect_during_request_neither_grants_nor_loses_it` |
| 14 | Duplicate consent events | `test_duplicate_yes_does_not_grant_twice`, `test_duplicate_no_is_recorded_once`, `test_yes_without_open_request_grants_nothing` |
| 15 | Refresh / reconnect | `test_refresh_restores_pending_consent`, the disconnect test, reducer pending-consent tests |
| 16 | Progression through the levels | `test_progressive_scaffolding_levels_escalate`, `test_policy_level_progression` |
| 17 | Teach-back completed | `test_teach_back_completes_to_listening`, `test_complete_while_teach_back` |
| 18 | Completed with a timer or intervention active | `test_complete_while_requesting_consent`, `test_complete_while_teach_back`, `test_pause_resume_and_complete` |

The unit tests live in `backend/tests/unit/test_caie_state_machine.py`, `test_caie_holds_and_speaking_time.py`, `test_consent_controller.py`, `test_preferences_and_timer.py` and `test_engines.py`. The API and WebSocket tests live in `backend/tests/api/test_caie_scenarios.py`, `test_api.py`, `test_speaking_time_api.py` and `test_websocket.py`. The whole backend suite passes; see the handoff for the exact commands.

## 7. Known limitations

1. **Runtime state is in process memory.** The open episode, holds and speaking clock live there. After a backend restart, the session reloads from the database in LISTENING, and an open recall episode, including a pending request, is lost. It is not marked `superseded`.
2. **One runtime per session, shared by every tab.** Two tabs on one session share holds: one tab's TTS holds the timer for both.
3. **Holds rely on client signals.** A client that never sends them gets no hold, which is the pre-Task-1 behaviour. A malicious client could hold time for at most 120 s per signal.
4. **Teach-back is not graded** (§5), and there is no dedicated "direct answer" level separate from the full explanation.
5. **Recall detection is heuristic:** a 4 s silence threshold plus filler and phrase patterns. `ReasoningService.analyze_recall_context` (Gemini) is not used.
6. **Silence detection depends on browser STT events.** Without the Web Speech API (for example in Firefox), only typed turns drive the engine.

## 8. Defects fixed during this task

| Defect | Root cause | Fix | Test |
|---|---|---|---|
| A duplicate or late **"Yes"** granted further, more direct help (a double-click or retry escalated from level 1 to level 2) | `InterventionService.consent` honoured any granting decision in TEACH_BACK, LISTENING, THINKING and WAITING_AGAIN, including a bare YES that answered no question | A bare YES now grants only while REQUESTING_CONSENT. HELP_ME and EXPLICIT_ANSWER_REQUEST still grant in any active state. | `test_duplicate_yes_does_not_grant_twice`, `test_yes_without_open_request_grants_nothing` |
| A duplicate **"No"** repeated, and re-spoke, "take your time" | The orchestrator acknowledged any non-granting decision when the state was WAITING_AGAIN, even when the engine had ignored it | Acknowledge only when the engine emitted CONSENT_DENIED | `test_duplicate_no_is_recorded_once` |
| *(Task 1)* Thinking time ran while Explanix was speaking | No notion of assistant speech in the engine | `Hold` mechanism and `ASSISTANT_SPEECH_*` messages | `test_caie_holds_and_speaking_time.py` |
| *(Task 1)* A refresh mid-request lost the consent card | The request was only sent as an event | `recall.pending_consent` in snapshots | `test_refresh_restores_pending_consent`, reducer tests |
