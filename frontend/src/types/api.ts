/**
 * API contract types — mirror of backend/app/schemas/*.py.
 * Keep in sync: a change here without a backend change (or vice versa) is a bug.
 * See docs/api.md.
 */

import type { SessionEvent } from "./events";

// ---- Enums -------------------------------------------------------------------

export type SessionStatus = "active" | "paused" | "completed";

export const INTERVENTION_STATES = [
  "LISTENING",
  "THINKING",
  "REQUESTING_CONSENT",
  "WAITING_AGAIN",
  "ASSISTING",
  "TEACH_BACK",
  "PAUSED",
  "COMPLETED",
] as const;
export type InterventionState = (typeof INTERVENTION_STATES)[number];

/** UI presentation state: CAIE state plus the client-only AI_SPEAKING overlay. */
export type PresentationState = InterventionState | "AI_SPEAKING";

export type ConsentDecision =
  | "yes"
  | "no"
  | "wait"
  | "help_me"
  | "explicit_answer_request"
  | "unanswered"
  | "unclear";
export type SubmittableConsentDecision = Exclude<ConsentDecision, "unanswered" | "unclear">;
export type ConsentSource = "button" | "voice" | "text";

export type AssistanceLevel = 1 | 2 | 3 | 4;
export type LearningPace = "quick" | "balanced" | "patient" | "custom";
export type TimeoutBehavior = "auto_explain" | "continue_waiting" | "skip_concept";
export type ConceptOutcome =
  | "independent"
  | "hint_assisted"
  | "self_corrected"
  | "explanation_assisted"
  | "needs_revision"
  | "not_covered";
export type MessageRole = "student" | "assistant" | "system";
export type Difficulty = "introductory" | "intermediate" | "advanced";

// ---- Preferences ------------------------------------------------------------

export interface LearningTimingSettings {
  learning_pace: LearningPace;
  thinking_interval_seconds: number;
  permission_request_limit: number;
  timeout_behavior: TimeoutBehavior;
  /** Computed by the server: T_interval × (N + 1). */
  readonly max_wait_seconds?: number;
}

export interface VoicePreferences {
  tts_enabled: boolean;
  voice_name: string | null;
  speech_rate: number;
  spoken_consent_enabled: boolean;
}

export interface LanguageSupport {
  code: string;
  label: string;
  tts_supported: boolean;
  stt_supported: boolean;
  tts_model: string | null;
  notes: string | null;
}

export interface VoiceCapabilitiesResponse {
  tts_provider: string;
  stt_provider: string;
  elevenlabs_configured: boolean;
  tts_streaming_supported: boolean;
  stt_realtime_supported: boolean;
  supported_languages: LanguageSupport[];
  default_voice_id: string | null;
}

export interface TTSSynthesisRequest {
  text: string;
  language: string;
  voice_id?: string | null;
  speech_rate?: number;
}

export interface STTTokenResponse {
  provider: string;
  token: string;
  ws_url: string;
  model_id: string;
  language_code: string | null;
  expires_in_seconds: number;
}

export interface UserPreferences extends LearningTimingSettings {
  preferred_language: string;
  voice: VoicePreferences;
}

// ---- Topics -------------------------------------------------------------------

export interface ExpectedPoint {
  id: string;
  text: string;
  keywords: string[];
  min_matches: number;
}

export interface Concept {
  id: string;
  name: string;
  definition: string;
  essential_facts: string[];
  relationships: { target_concept_id: string; relation: string }[];
  expected_points: ExpectedPoint[];
  socratic_questions: string[];
  hints: string[];
}

export interface MisconceptionDefinition {
  id: string;
  concept_id: string;
  statement: string;
  correction: string;
  indicators: string[];
}

export interface TopicSummary {
  id: string;
  subject: string;
  name: string;
  description: string;
  difficulty: Difficulty;
  estimated_minutes: number;
  concept_count: number;
  accent: "leaf" | "ember" | "ink" | string;
}

export interface TopicDetail extends TopicSummary {
  concepts: Concept[];
  misconceptions: MisconceptionDefinition[];
  example_questions: string[];
}

// ---- Learning sessions ---------------------------------------------------------

export interface ConceptProgress {
  concept_id: string;
  name: string;
  completeness: number;
  correctness: number;
  max_assistance_level: AssistanceLevel | null;
  has_open_misconception: boolean;
  is_current: boolean;
}

export interface RecallStatus {
  episode_id: string;
  concept_id: string | null;
  started_at: string;
  elapsed_seconds: number;
  attempts_made: number;
  attempt_limit: number;
  thinking_interval_seconds: number;
  max_wait_seconds: number;
  next_request_in_seconds: number | null;
  remaining_seconds: number;
  timed_out: boolean;
  /** True while thinking time is on hold because the learner or Explanix is speaking. */
  timer_held: boolean;
  /** The open permission request (only while state is REQUESTING_CONSENT). */
  pending_consent: { attempt: number; attempt_limit: number; prompt: string; elapsed_at_request: number } | null;
}

export interface ConversationMessage {
  id: string;
  role: MessageRole;
  text: string;
  kind: string | null;
  created_at: string;
}

export interface LearningSession {
  id: string;
  user_id: string;
  topic_id: string;
  subject: string;
  topic_name: string;
  status: SessionStatus;
  state: InterventionState;
  settings: LearningTimingSettings;
  current_concept_id: string | null;
  concepts: ConceptProgress[];
  recall: RecallStatus | null;
  started_at: string;
  ended_at: string | null;
  elapsed_seconds: number;
  messages: ConversationMessage[];
}

export interface SessionSummary {
  id: string;
  topic_id: string;
  subject: string;
  topic_name: string;
  status: SessionStatus;
  started_at: string;
  ended_at: string | null;
  /** Active (unpaused) session time; for unfinished sessions, up to the last activity. */
  duration_seconds: number;
  /** Time the learner actually spent speaking. */
  speaking_seconds: number;
  concepts_total: number;
  concepts_independent: number;
  is_sample: boolean;
}

export interface CreateSessionRequest {
  topic_id: string;
  settings?: Omit<LearningTimingSettings, "max_wait_seconds">;
}

export interface SpeechSubmission {
  text: string;
  is_final?: boolean;
  confidence?: number | null;
  language?: string | null;
}

export interface ConsentSubmission {
  decision?: SubmittableConsentDecision;
  utterance?: string;
  source: ConsentSource;
}

export interface ConceptEvaluation {
  concept_id: string;
  covered_point_ids: string[];
  missing_point_ids: string[];
  correctness: number;
  completeness: number;
}

export interface ExplanationEvaluation {
  source: "gemini" | "heuristic" | string;
  concepts: ConceptEvaluation[];
  misconceptions: { misconception_id: string; concept_id: string; evidence: string }[];
  feedback: string | null;
}

export interface ActionResult {
  session: LearningSession;
  events: SessionEvent[];
}
export interface SpeechResult extends ActionResult {
  evaluation: ExplanationEvaluation | null;
}
export interface ConsentResult extends ActionResult {
  interpreted: ConsentDecision;
  granted: boolean;
}
export interface TimelineResponse {
  session_id: string;
  events: SessionEvent[];
}

// ---- Report ----------------------------------------------------------------------

export interface ConceptReport {
  concept_id: string;
  name: string;
  outcome: ConceptOutcome;
  correctness: number;
  completeness: number;
  covered_points: string[];
  missing_points: string[];
  assistance_levels: AssistanceLevel[];
}

export interface LearningReport {
  session_id: string;
  topic_id: string;
  subject: string;
  topic_name: string;
  duration_seconds: number;
  speaking_seconds: number;
  status: SessionStatus;
  concepts: ConceptReport[];
  outcome_counts: Record<ConceptOutcome, number>;
  misconceptions: { concept_id: string; statement: string; correction: string; resolved: boolean }[];
  interventions: {
    consent_requests: number;
    granted: number;
    declined: number;
    unanswered: number;
    direct_requests: number;
    /** Explanations given automatically at T_max ("explain automatically"), not requested. */
    auto_explanations?: number;
    assistance_levels: Record<string, number>;
  };
  conceptual_correctness: number;
  concept_completeness: number;
  suggested_next: { topic_id: string; focus_concept_ids: string[]; reason: string } | null;
  generated_at: string;
  is_sample: boolean;
}

// ---- Dashboard / auth / health -------------------------------------------------------

export interface DashboardResponse {
  display_name: string | null;
  data_source: "live" | "sample";
  stats: {
    sessions_completed: number;
    /** Minutes the learner actually spent speaking (one decimal), not session duration. */
    minutes_explaining: number;
    concepts_explained: number;
    independent_recall_rate: number;
    consent_respected_rate: number;
    streak_days: number;
  };
  continue_session: SessionSummary | null;
  recent_sessions: SessionSummary[];
  mastery: {
    topic_id: string;
    subject: string;
    topic_name: string;
    mastery: number;
    concepts_mastered: number;
    concepts_total: number;
  }[];
  revision: { topic_id: string; concept_id: string; concept_name: string; reason: string }[];
  topics: TopicSummary[];
}

export interface AuthSessionResponse {
  user_id: string;
  email: string | null;
  display_name: string | null;
  auth_mode: "supabase" | "development";
  is_development_user: boolean;
}

export interface HealthResponse {
  status: "ok";
  service: string;
  version: string;
  environment: string;
  database_backend?: string;
  ai_provider?: string;
  ai_model?: string | null;
  auth_mode?: string;
  checks?: Record<string, string>;
}

export interface ApiErrorBody {
  error: { code: string; message: string; details?: unknown };
}
