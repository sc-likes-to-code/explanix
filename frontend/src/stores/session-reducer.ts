/**
 * Pure reducer for live learning-session state.
 *
 * Events can arrive twice — once in a REST response and once over the
 * WebSocket — so every event is deduplicated by id before it is applied.
 * The server remains the source of truth: whenever a full LearningSession
 * snapshot arrives, it replaces the derived fields.
 */

import type { ConversationMessage, InterventionState, LearningSession } from "@/types/api";
import type { EventPayloads, SessionEvent } from "@/types/events";

export interface ConsentPrompt {
  episodeId: string;
  attempt: number;
  attemptLimit: number;
  maxWaitSeconds: number;
  prompt: string;
  receivedAt: number;
  elapsedAtRequest: number;
}

export interface MisconceptionNotice {
  id: string;
  statement: string;
  correction: string;
  evidence: string;
}

export interface LiveSessionState {
  session: LearningSession | null;
  state: InterventionState | null;
  messages: ConversationMessage[];
  partialTranscript: string;
  consent: ConsentPrompt | null;
  misconceptions: MisconceptionNotice[];
  seenEventIds: Set<string>;
  lastError: string | null;
  /** Client receipt time of the last recall snapshot, used for local countdowns. */
  recallSyncedAt: number | null;
  /** Client receipt time of the last session snapshot; the live clock counts from here. */
  sessionSyncedAt: number | null;
}

export const initialLiveState = (): LiveSessionState => ({
  session: null,
  state: null,
  messages: [],
  partialTranscript: "",
  consent: null,
  misconceptions: [],
  seenEventIds: new Set(),
  lastError: null,
  recallSyncedAt: null,
  sessionSyncedAt: null,
});

/** Rebuild the open permission request from a snapshot (after a refresh or reconnect). */
function consentFromSnapshot(session: LearningSession, now: number): ConsentPrompt | null {
  const recall = session.recall;
  const pending = recall?.pending_consent;
  if (session.state !== "REQUESTING_CONSENT" || !recall || !pending) return null;
  return {
    episodeId: recall.episode_id,
    attempt: pending.attempt,
    attemptLimit: pending.attempt_limit,
    maxWaitSeconds: recall.max_wait_seconds,
    prompt: pending.prompt,
    receivedAt: now,
    elapsedAtRequest: recall.elapsed_seconds,
  };
}

export function applySnapshot(state: LiveSessionState, session: LearningSession, now = Date.now()): LiveSessionState {
  const messages = session.messages.length ? session.messages : state.messages;
  return {
    ...state,
    session,
    state: session.state,
    messages,
    // A live CONSENT_REQUESTED event wins; otherwise the snapshot restores the
    // open request, so refreshing mid-request still shows the Yes / No card.
    consent: session.state === "REQUESTING_CONSENT" ? (state.consent ?? consentFromSnapshot(session, now)) : null,
    recallSyncedAt: session.recall ? now : null,
    sessionSyncedAt: now,
  };
}

/**
 * Session time to display. The server's elapsed_seconds is exact as of the
 * snapshot it came with, so count forward from when that snapshot arrived.
 * Snapshots refresh during a session; counting from page load instead would
 * add the same time twice.
 */
export function liveElapsedSeconds(state: LiveSessionState, now: number): number {
  const { session, sessionSyncedAt } = state;
  if (!session) return 0;
  const frozen = state.state === "PAUSED" || state.state === "COMPLETED";
  if (frozen || sessionSyncedAt === null) return session.elapsed_seconds;
  return session.elapsed_seconds + Math.max(0, (now - sessionSyncedAt) / 1000);
}

function upsertMessage(messages: ConversationMessage[], message: ConversationMessage) {
  if (messages.some((m) => m.id === message.id)) return messages;
  return [...messages, message];
}

export function applyEvent(state: LiveSessionState, event: SessionEvent, now = Date.now()): LiveSessionState {
  if (state.seenEventIds.has(event.id)) return state;
  const seenEventIds = new Set(state.seenEventIds).add(event.id);
  const next: LiveSessionState = { ...state, seenEventIds };

  switch (event.type) {
    case "STATE_CHANGED": {
      const p = event.payload as EventPayloads["STATE_CHANGED"];
      next.state = p.current;
      if (p.current !== "REQUESTING_CONSENT") next.consent = null;
      return next;
    }
    case "TRANSCRIPT_UPDATED": {
      const p = event.payload as EventPayloads["TRANSCRIPT_UPDATED"];
      if (!p.is_final) {
        next.partialTranscript = p.text;
        return next;
      }
      next.partialTranscript = "";
      next.messages = upsertMessage(state.messages, {
        id: p.message_id,
        role: "student",
        text: p.text,
        kind: null,
        created_at: event.occurred_at,
      });
      return next;
    }
    case "ASSISTANT_MESSAGE": {
      const p = event.payload as EventPayloads["ASSISTANT_MESSAGE"];
      next.messages = upsertMessage(state.messages, {
        id: p.message_id,
        role: "assistant",
        text: p.text,
        kind: p.kind,
        created_at: event.occurred_at,
      });
      return next;
    }
    case "CONSENT_REQUESTED": {
      const p = event.payload as EventPayloads["CONSENT_REQUESTED"];
      next.state = "REQUESTING_CONSENT";
      next.consent = {
        episodeId: p.episode_id,
        attempt: p.attempt,
        attemptLimit: p.attempt_limit,
        maxWaitSeconds: p.max_wait_seconds,
        prompt: p.prompt,
        receivedAt: now,
        elapsedAtRequest: p.elapsed_seconds,
      };
      return next;
    }
    case "CONSENT_GRANTED":
    case "CONSENT_DENIED":
      next.consent = null;
      return next;
    case "MISCONCEPTION_DETECTED": {
      const p = event.payload as EventPayloads["MISCONCEPTION_DETECTED"];
      if (!state.misconceptions.some((m) => m.id === p.misconception_id)) {
        next.misconceptions = [
          ...state.misconceptions,
          { id: p.misconception_id, statement: p.statement, correction: p.correction, evidence: p.evidence },
        ];
      }
      return next;
    }
    case "SESSION_PAUSED":
      next.state = "PAUSED";
      next.consent = null;
      return next;
    case "SESSION_RESUMED":
      next.state = "LISTENING";
      return next;
    case "SESSION_COMPLETED":
      next.state = "COMPLETED";
      next.consent = null;
      return next;
    case "ERROR": {
      const p = event.payload as EventPayloads["ERROR"];
      next.lastError = p.message;
      return next;
    }
    default:
      return next;
  }
}

export function applyEvents(state: LiveSessionState, events: SessionEvent[], now = Date.now()): LiveSessionState {
  return events.reduce((acc, e) => applyEvent(acc, e, now), state);
}
