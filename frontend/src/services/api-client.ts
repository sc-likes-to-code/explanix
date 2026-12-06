/**
 * Centralized, typed REST client for the Explanix API.
 *
 * - Base URL from NEXT_PUBLIC_API_URL
 * - Bearer token from the auth layer (Supabase access token, or none in dev mode)
 * - Every failure is normalized into ApiError {status, code, message}
 * - All calls accept an AbortSignal for cancellation
 */

import { env } from "@/lib/env";
import type {
  ActionResult,
  ApiErrorBody,
  AuthSessionResponse,
  ConsentResult,
  ConsentSubmission,
  CreateSessionRequest,
  DashboardResponse,
  HealthResponse,
  LearningReport,
  LearningSession,
  SessionSummary,
  SpeechResult,
  SpeechSubmission,
  STTTokenResponse,
  TimelineResponse,
  TopicDetail,
  TopicSummary,
  TTSSynthesisRequest,
  UserPreferences,
  VoiceCapabilitiesResponse,
} from "@/types/api";

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string,
    message: string,
    public readonly details?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }

  get isNetwork() {
    return this.status === 0;
  }
}

type TokenProvider = () => Promise<string | null>;
let tokenProvider: TokenProvider = async () => null;

/** Registered once by the AuthProvider. */
export function setTokenProvider(provider: TokenProvider) {
  tokenProvider = provider;
}

export function getAccessToken() {
  return tokenProvider();
}

interface RequestOptions {
  method?: "GET" | "POST" | "PUT";
  body?: unknown;
  signal?: AbortSignal;
}

async function request<T>(path: string, { method = "GET", body, signal }: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const token = await tokenProvider();
  if (token) headers.Authorization = `Bearer ${token}`;

  let response: Response;
  try {
    response = await fetch(`${env.apiUrl}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(0, "network_error", "Can't reach the Explanix server. Is the backend running?");
  }

  if (!response.ok) {
    let parsed: ApiErrorBody | null = null;
    try {
      parsed = (await response.json()) as ApiErrorBody;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(
      response.status,
      parsed?.error?.code ?? "http_error",
      parsed?.error?.message ?? `Request failed (${response.status})`,
      parsed?.error?.details,
    );
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

const v1 = (path: string) => `/api/v1${path}`;

export const api = {
  health: (signal?: AbortSignal) => request<HealthResponse>(v1("/health"), { signal }),
  authSession: (signal?: AbortSignal) => request<AuthSessionResponse>(v1("/auth/session"), { method: "POST", signal }),

  getPreferences: (signal?: AbortSignal) => request<UserPreferences>(v1("/preferences"), { signal }),
  putPreferences: (prefs: UserPreferences, signal?: AbortSignal) =>
    request<UserPreferences>(v1("/preferences"), { method: "PUT", body: prefs, signal }),

  listTopics: (signal?: AbortSignal) => request<TopicSummary[]>(v1("/topics"), { signal }),
  getTopic: (id: string, signal?: AbortSignal) => request<TopicDetail>(v1(`/topics/${encodeURIComponent(id)}`), { signal }),

  createSession: (body: CreateSessionRequest, signal?: AbortSignal) =>
    request<LearningSession>(v1("/learning/sessions"), { method: "POST", body, signal }),
  listSessions: (signal?: AbortSignal) => request<SessionSummary[]>(v1("/learning/sessions"), { signal }),
  getSession: (id: string, signal?: AbortSignal) => request<LearningSession>(v1(`/learning/sessions/${id}`), { signal }),
  submitSpeech: (id: string, body: SpeechSubmission, signal?: AbortSignal) =>
    request<SpeechResult>(v1(`/learning/sessions/${id}/speech`), { method: "POST", body, signal }),
  pause: (id: string) => request<ActionResult>(v1(`/learning/sessions/${id}/pause`), { method: "POST" }),
  resume: (id: string) => request<ActionResult>(v1(`/learning/sessions/${id}/resume`), { method: "POST" }),
  complete: (id: string) => request<ActionResult>(v1(`/learning/sessions/${id}/complete`), { method: "POST" }),
  consent: (id: string, body: ConsentSubmission) =>
    request<ConsentResult>(v1(`/learning/sessions/${id}/consent`), { method: "POST", body }),
  timeline: (id: string, signal?: AbortSignal) =>
    request<TimelineResponse>(v1(`/learning/sessions/${id}/timeline`), { signal }),
  report: (id: string, signal?: AbortSignal) => request<LearningReport>(v1(`/learning/sessions/${id}/report`), { signal }),

  dashboard: (signal?: AbortSignal) => request<DashboardResponse>(v1("/dashboard"), { signal }),

  voiceCapabilities: (signal?: AbortSignal) => request<VoiceCapabilitiesResponse>(v1("/voice/capabilities"), { signal }),
  createSttToken: (language: string, signal?: AbortSignal) =>
    request<STTTokenResponse>(v1("/voice/stt/token"), { method: "POST", body: { language }, signal }),
  synthesizeSpeech: async (body: TTSSynthesisRequest, signal?: AbortSignal): Promise<Blob> => {
    const headers: Record<string, string> = { "Content-Type": "application/json", Accept: "audio/mpeg" };
    const token = await tokenProvider();
    if (token) headers.Authorization = `Bearer ${token}`;
    let response: Response;
    try {
      response = await fetch(`${env.apiUrl}${v1("/voice/tts")}`, {
        method: "POST",
        headers,
        body: JSON.stringify(body),
        signal,
      });
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") throw error;
      throw new ApiError(0, "network_error", "Can't reach the Explanix voice service.");
    }
    if (!response.ok) {
      let parsed: ApiErrorBody | null = null;
      try {
        parsed = (await response.json()) as ApiErrorBody;
      } catch {
        /* non-JSON */
      }
      throw new ApiError(
        response.status,
        parsed?.error?.code ?? "voice_error",
        parsed?.error?.message ?? `Voice synthesis failed (${response.status})`,
        parsed?.error?.details,
      );
    }
    return response.blob();
  },
};

/** True when the API said the thing asked for doesn't exist (or isn't the caller's). */
export function isNotFound(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404;
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}
