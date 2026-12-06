/**
 * Session events — mirror of backend/app/schemas/events.py.
 * Every server→client WebSocket message (after READY) is a SessionEvent.
 */

import type { AssistanceLevel, ConsentDecision, InterventionState } from "./api";

export const SESSION_EVENT_TYPES = [
  "STUDENT_SPEECH_STARTED",
  "STUDENT_SPEECH_ENDED",
  "TRANSCRIPT_UPDATED",
  "RECALL_DETECTED",
  "CONSENT_REQUESTED",
  "CONSENT_GRANTED",
  "CONSENT_DENIED",
  "INTERVENTION_STARTED",
  "INTERVENTION_COMPLETED",
  "MISCONCEPTION_DETECTED",
  "SESSION_PAUSED",
  "SESSION_RESUMED",
  "SESSION_COMPLETED",
  "STATE_CHANGED",
  "RECALL_TIMEOUT",
  "EVALUATION_UPDATED",
  "ASSISTANT_MESSAGE",
  "CONCEPT_ADVANCED",
  "ERROR",
] as const;
export type SessionEventType = (typeof SESSION_EVENT_TYPES)[number];

export interface EventPayloads {
  STUDENT_SPEECH_STARTED: { at: string };
  STUDENT_SPEECH_ENDED: { at: string };
  TRANSCRIPT_UPDATED: { message_id: string; text: string; is_final: boolean; full_transcript_chars: number };
  RECALL_DETECTED: { episode_id: string; concept_id: string | null; signal: string; confidence: number };
  CONSENT_REQUESTED: {
    episode_id: string;
    attempt: number;
    attempt_limit: number;
    elapsed_seconds: number;
    max_wait_seconds: number;
    remaining_seconds: number;
    prompt: string;
  };
  CONSENT_GRANTED: { episode_id: string; decision: ConsentDecision; source: string; utterance: string | null };
  CONSENT_DENIED: { episode_id: string; decision: ConsentDecision; source: string; utterance: string | null };
  INTERVENTION_STARTED: { episode_id: string; concept_id: string | null; level: AssistanceLevel; message: string | null };
  INTERVENTION_COMPLETED: { episode_id: string; concept_id: string | null; level: AssistanceLevel; message: string | null };
  MISCONCEPTION_DETECTED: {
    misconception_id: string;
    concept_id: string;
    statement: string;
    correction: string;
    evidence: string;
  };
  SESSION_PAUSED: { reason?: string };
  SESSION_RESUMED: Record<string, never>;
  SESSION_COMPLETED: Record<string, never>;
  STATE_CHANGED: { previous: InterventionState; current: InterventionState; reason: string };
  RECALL_TIMEOUT: { episode_id: string; behavior: string; elapsed_seconds: number };
  EVALUATION_UPDATED: Record<string, unknown>;
  ASSISTANT_MESSAGE: {
    message_id: string;
    text: string;
    kind:
      | "consent_request"
      | "scaffold"
      | "scaffold_socratic"
      | "scaffold_hint"
      | "scaffold_partial"
      | "scaffold_full"
      | "teach_back_prompt"
      | "feedback"
      | "system";
    speak: boolean;
  };
  CONCEPT_ADVANCED: { previous: string | null; current: string | null; skipped?: boolean };
  ERROR: { code: string; message: string };
}

export interface SessionEvent<T extends SessionEventType = SessionEventType> {
  id: string;
  type: T;
  session_id: string;
  occurred_at: string;
  payload: EventPayloads[T];
}

export type ClientMessage =
  | { type: "AUTH"; token: string | null }
  | { type: "SPEECH_STARTED" }
  | { type: "SPEECH_ENDED" }
  /** Explanix's own voice output started / ended (or was interrupted): holds thinking time. */
  | { type: "ASSISTANT_SPEECH_STARTED" }
  | { type: "ASSISTANT_SPEECH_ENDED"; interrupted?: boolean }
  | { type: "TRANSCRIPT"; text: string; is_final: boolean; confidence?: number | null; language?: string }
  | { type: "CONSENT"; decision?: ConsentDecision; utterance?: string }
  | { type: "PING" };

export type ServerControlMessage = { type: "READY"; session_id: string } | { type: "PONG" };

export function isEvent<T extends SessionEventType>(event: SessionEvent, type: T): event is SessionEvent<T> {
  return event.type === type;
}
