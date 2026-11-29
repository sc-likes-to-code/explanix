/**
 * Learning-session state (client). Separate from:
 *  - server state (fetched with useApi; dashboard, topics, reports), and
 *  - UI state (local component state: dialogs, form fields).
 */

import { create } from "zustand";

import { applyEvents, applySnapshot, initialLiveState, type LiveSessionState } from "@/stores/session-reducer";
import type { LearningSession } from "@/types/api";
import type { SessionEvent } from "@/types/events";

interface SessionStore extends LiveSessionState {
  aiSpeaking: boolean;
  reset: () => void;
  setSnapshot: (session: LearningSession) => void;
  receive: (events: SessionEvent[]) => void;
  setAiSpeaking: (speaking: boolean) => void;
  clearError: () => void;
}

export const useSessionStore = create<SessionStore>((set) => ({
  ...initialLiveState(),
  aiSpeaking: false,
  reset: () => set({ ...initialLiveState(), aiSpeaking: false }),
  setSnapshot: (session) => set((s) => applySnapshot(s, session)),
  receive: (events) => set((s) => applyEvents(s, events)),
  setAiSpeaking: (aiSpeaking) => set({ aiSpeaking }),
  clearError: () => set({ lastError: null }),
}));
