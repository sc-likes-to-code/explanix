import type { ConceptOutcome, LearningPace, PresentationState, TimeoutBehavior } from "@/types/api";

/** Thinking-interval presets (T_interval). Must match backend PACE_INTERVAL_SECONDS. */
export const PACE_PRESETS: Record<Exclude<LearningPace, "custom">, { seconds: number; label: string; blurb: string }> = {
  quick: { seconds: 15, label: "Quick", blurb: "Short pauses. For revision you mostly know." },
  balanced: { seconds: 45, label: "Balanced", blurb: "Room to think. Our recommended default." },
  patient: { seconds: 120, label: "Patient", blurb: "Long, unhurried thinking for hard material." },
};

export const THINKING_INTERVAL_MIN = 5;
export const THINKING_INTERVAL_MAX = 300;
export const PERMISSION_LIMITS = [1, 2, 3] as const;

/** T_max = T_interval × (N + 1) — mirrors backend max_wait_seconds(). */
export function maxWaitSeconds(intervalSeconds: number, permissionLimit: number): number {
  return intervalSeconds * (permissionLimit + 1);
}

export function intervalForPace(pace: LearningPace, custom: number): number {
  return pace === "custom" ? custom : PACE_PRESETS[pace].seconds;
}

export const TIMEOUT_BEHAVIORS: Record<TimeoutBehavior, { label: string; description: string }> = {
  auto_explain: {
    label: "Explain automatically",
    description: "After the final timer runs out, Explanix explains the concept for you.",
  },
  continue_waiting: {
    label: "Keep listening quietly",
    description: "Explanix stops asking and simply waits. Say “help me” any time.",
  },
  skip_concept: {
    label: "Move on, revisit later",
    description: "The concept is marked for revision and you continue with the next idea.",
  },
};

type StateTone = "chalk" | "marker" | "sky" | "slate" | "ink";

export const STATE_META: Record<PresentationState, { label: string; hint: string; tone: StateTone }> = {
  LISTENING: { label: "Listening", hint: "Explain it in your own words.", tone: "chalk" },
  THINKING: { label: "Thinking time", hint: "Take your time. Silence is welcome here.", tone: "marker" },
  REQUESTING_CONSENT: { label: "Asking first", hint: "Would a hint help? It's your call.", tone: "marker" },
  WAITING_AGAIN: { label: "Still your turn", hint: "Keep thinking. Say “help me” whenever you like.", tone: "marker" },
  ASSISTING: { label: "Helping", hint: "Preparing a nudge — just enough, not the answer.", tone: "sky" },
  AI_SPEAKING: { label: "Explanix is speaking", hint: "Listen, then pick up where you left off.", tone: "sky" },
  TEACH_BACK: { label: "Teach it back", hint: "Now explain it back, as if teaching a friend.", tone: "chalk" },
  PAUSED: { label: "Paused", hint: "Timers are stopped. Resume when ready.", tone: "slate" },
  COMPLETED: { label: "Session complete", hint: "Your report is ready.", tone: "ink" },
};

/** Shown instead of "Listening" while the microphone is off: nothing is being heard. */
export const MIC_OFF_META: { label: string; hint: string; tone: StateTone } = {
  label: "Mic off",
  hint: "Tap “Start speaking” to talk, or type instead.",
  tone: "slate",
};

/** Presentation for a state, accounting for the microphone being off. */
export function stateMeta(state: PresentationState, micOff = false) {
  return micOff && state === "LISTENING" ? MIC_OFF_META : STATE_META[state];
}

export const TONE_CLASSES: Record<StateTone, { text: string; bg: string; soft: string; ring: string; dot: string }> = {
  chalk: { text: "text-chalk", bg: "bg-chalk", soft: "bg-chalk-soft", ring: "ring-chalk/30", dot: "bg-chalk" },
  marker: { text: "text-[#8a5a00]", bg: "bg-marker", soft: "bg-marker-soft", ring: "ring-marker/40", dot: "bg-marker" },
  sky: { text: "text-sky", bg: "bg-sky", soft: "bg-sky-soft", ring: "ring-sky/30", dot: "bg-sky" },
  slate: { text: "text-slate", bg: "bg-slate", soft: "bg-paper-deep", ring: "ring-slate/30", dot: "bg-slate" },
  ink: { text: "text-ink", bg: "bg-ink", soft: "bg-paper-deep", ring: "ring-ink/20", dot: "bg-ink" },
};

export const OUTCOME_META: Record<ConceptOutcome, { label: string; description: string; className: string }> = {
  independent: { label: "Explained independently", description: "No help needed.", className: "bg-chalk text-primary-foreground" },
  self_corrected: { label: "Self-corrected", description: "Caught and fixed a misconception alone.", className: "bg-chalk-soft text-chalk-deep" },
  hint_assisted: { label: "Hint-assisted recall", description: "Recalled after a question or hint.", className: "bg-marker-soft text-[#7a4f00]" },
  explanation_assisted: { label: "Explanation-assisted", description: "Understood after an explanation.", className: "bg-sky-soft text-sky" },
  needs_revision: { label: "Needs revision", description: "Worth another go soon.", className: "bg-coral-soft text-coral" },
  not_covered: { label: "Not covered", description: "Not reached this session.", className: "bg-paper-deep text-ink-soft" },
};

export const ASSISTANCE_LEVEL_LABEL: Record<number, string> = {
  1: "Socratic question",
  2: "Hint",
  3: "Partial explanation",
  4: "Full explanation",
};

export const SUBJECT_ACCENT: Record<string, { text: string; bg: string; soft: string }> = {
  leaf: { text: "text-subject-leaf", bg: "bg-subject-leaf", soft: "bg-[#e5f1e9]" },
  ember: { text: "text-subject-ember", bg: "bg-subject-ember", soft: "bg-[#f9e8dc]" },
  ink: { text: "text-subject-ink", bg: "bg-subject-ink", soft: "bg-[#e4e9f4]" },
};

export function subjectAccent(accent: string) {
  return SUBJECT_ACCENT[accent] ?? SUBJECT_ACCENT.ink;
}
