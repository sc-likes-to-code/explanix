import { describe, expect, it } from "vitest";

import { applyEvent, applyEvents, applySnapshot, initialLiveState, liveElapsedSeconds } from "@/stores/session-reducer";
import type { LearningSession } from "@/types/api";
import type { EventPayloads, SessionEvent, SessionEventType } from "@/types/events";

let n = 0;
function ev<T extends SessionEventType>(type: T, payload: EventPayloads[T], id = `e${++n}`): SessionEvent {
  return { id, type, session_id: "s1", occurred_at: "2026-11-29T10:00:00Z", payload } as SessionEvent;
}

const consentRequested = () =>
  ev("CONSENT_REQUESTED", {
    episode_id: "ep1",
    attempt: 1,
    attempt_limit: 2,
    elapsed_seconds: 45,
    max_wait_seconds: 135,
    remaining_seconds: 90,
    prompt: "Would a hint help?",
  });

describe("session reducer", () => {
  it("ignores an event delivered twice (REST + WebSocket)", () => {
    const msg = ev("ASSISTANT_MESSAGE", { message_id: "m1", text: "Hi", kind: "system", speak: true }, "dup");
    const once = applyEvent(initialLiveState(), msg);
    const twice = applyEvent(once, msg);
    expect(twice).toBe(once);
    expect(twice.messages).toHaveLength(1);
  });

  it("does not duplicate a message that arrives under two event ids", () => {
    const a = ev("ASSISTANT_MESSAGE", { message_id: "m1", text: "Hi", kind: "system", speak: true });
    const b = ev("ASSISTANT_MESSAGE", { message_id: "m1", text: "Hi", kind: "system", speak: true });
    expect(applyEvents(initialLiveState(), [a, b]).messages).toHaveLength(1);
  });

  it("opens a consent prompt and clears it when the learner answers", () => {
    let s = applyEvent(initialLiveState(), consentRequested(), 1000);
    expect(s.state).toBe("REQUESTING_CONSENT");
    expect(s.consent).toMatchObject({ attempt: 1, attemptLimit: 2, elapsedAtRequest: 45, receivedAt: 1000 });
    s = applyEvent(s, ev("CONSENT_DENIED", { episode_id: "ep1", decision: "no", source: "button", utterance: null }));
    expect(s.consent).toBeNull();
  });

  it("clears the consent prompt when the state moves on", () => {
    let s = applyEvent(initialLiveState(), consentRequested());
    s = applyEvent(s, ev("STATE_CHANGED", { previous: "REQUESTING_CONSENT", current: "WAITING_AGAIN", reason: "unanswered" }));
    expect(s.state).toBe("WAITING_AGAIN");
    expect(s.consent).toBeNull();
  });

  it("tracks partial then final transcripts", () => {
    let s = applyEvent(initialLiveState(), ev("TRANSCRIPT_UPDATED", { message_id: "t1", text: "plants use", is_final: false, full_transcript_chars: 10 }));
    expect(s.partialTranscript).toBe("plants use");
    expect(s.messages).toHaveLength(0);
    s = applyEvent(s, ev("TRANSCRIPT_UPDATED", { message_id: "t1", text: "plants use light", is_final: true, full_transcript_chars: 16 }));
    expect(s.partialTranscript).toBe("");
    expect(s.messages[0]).toMatchObject({ role: "student", text: "plants use light" });
  });

  it("pauses, resumes and completes", () => {
    let s = applyEvent(initialLiveState(), consentRequested());
    s = applyEvent(s, ev("SESSION_PAUSED", {} as EventPayloads["SESSION_PAUSED"]));
    expect(s.state).toBe("PAUSED");
    expect(s.consent).toBeNull();
    s = applyEvent(s, ev("SESSION_RESUMED", {} as EventPayloads["SESSION_RESUMED"]));
    expect(s.state).toBe("LISTENING");
    s = applyEvent(s, ev("SESSION_COMPLETED", {} as EventPayloads["SESSION_COMPLETED"]));
    expect(s.state).toBe("COMPLETED");
  });

  it("records each misconception once and surfaces errors", () => {
    const m = { misconception_id: "x", concept_id: "c", statement: "Plants eat soil", correction: "They make sugar", evidence: "eat soil" } as EventPayloads["MISCONCEPTION_DETECTED"];
    let s = applyEvents(initialLiveState(), [ev("MISCONCEPTION_DETECTED", m), ev("MISCONCEPTION_DETECTED", m)]);
    expect(s.misconceptions).toHaveLength(1);
    s = applyEvent(s, ev("ERROR", { code: "x", message: "Boom" } as EventPayloads["ERROR"]));
    expect(s.lastError).toBe("Boom");
  });

  it("lets a server snapshot override derived state", () => {
    let s = applyEvent(initialLiveState(), consentRequested());
    const snapshot = { state: "LISTENING", messages: [], recall: null } as unknown as LearningSession;
    s = applySnapshot(s, snapshot, 5);
    expect(s.state).toBe("LISTENING");
    expect(s.consent).toBeNull();
    expect(s.recallSyncedAt).toBeNull();
  });

  it("restores an open permission request from a snapshot after a refresh", () => {
    const snapshot = {
      state: "REQUESTING_CONSENT",
      messages: [],
      recall: {
        episode_id: "ep9",
        elapsed_seconds: 52,
        max_wait_seconds: 135,
        timer_held: false,
        pending_consent: { attempt: 2, attempt_limit: 2, prompt: "Last check from me", elapsed_at_request: 50 },
      },
    } as unknown as LearningSession;
    const s = applySnapshot(initialLiveState(), snapshot, 1000);
    expect(s.consent).toMatchObject({ episodeId: "ep9", attempt: 2, attemptLimit: 2, prompt: "Last check from me", maxWaitSeconds: 135 });
  });

  it("keeps the live consent event over the snapshot copy", () => {
    let s = applyEvent(initialLiveState(), consentRequested());
    const snapshot = {
      state: "REQUESTING_CONSENT",
      messages: [],
      recall: { episode_id: "other", elapsed_seconds: 1, max_wait_seconds: 135, pending_consent: { attempt: 9, attempt_limit: 9, prompt: "x", elapsed_at_request: 1 } },
    } as unknown as LearningSession;
    s = applySnapshot(s, snapshot, 5);
    expect(s.consent?.episodeId).toBe("ep1");
  });

  it("does not invent a consent card outside REQUESTING_CONSENT", () => {
    const snapshot = { state: "WAITING_AGAIN", messages: [], recall: { episode_id: "ep", pending_consent: null } } as unknown as LearningSession;
    expect(applySnapshot(initialLiveState(), snapshot, 5).consent).toBeNull();
  });
});

describe("live session clock", () => {
  const snap = (elapsed: number, state = "LISTENING") =>
    ({ state, elapsed_seconds: elapsed, messages: [], recall: null }) as unknown as LearningSession;

  it("counts from the latest snapshot, not from page load", () => {
    // Loaded at t=0 with 0 s elapsed; a refreshed snapshot at t=60 s reports 60 s.
    let s = applySnapshot(initialLiveState(), snap(0), 0);
    s = applySnapshot(s, snap(60), 60_000);
    // At t=90 s the clock reads 90 s, not 60 + 90 = 150 s.
    expect(liveElapsedSeconds(s, 90_000)).toBe(90);
  });

  it("freezes at the server value while paused and continues from it on resume", () => {
    let s = applySnapshot(initialLiveState(), snap(0), 0);
    s = applySnapshot(s, snap(120, "PAUSED"), 120_000);
    expect(liveElapsedSeconds(s, 300_000)).toBe(120);
    // Resumed at t=300 s: paused time is not counted.
    s = applySnapshot(s, snap(120), 300_000);
    expect(liveElapsedSeconds(s, 310_000)).toBe(130);
  });
});
