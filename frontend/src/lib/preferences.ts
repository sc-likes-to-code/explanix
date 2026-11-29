import type { UserPreferences } from "@/types/api";

/**
 * The user-editable part of the preferences, normalised for comparison.
 *
 * Dirty-state checks compare only these fields, so server-derived values
 * (e.g. `max_wait_seconds`), key order in API responses, and floating-point
 * noise from the rate slider can never make an untouched form look modified.
 */
export function editablePreferences(p: UserPreferences) {
  return {
    preferred_language: p.preferred_language,
    learning_pace: p.learning_pace,
    thinking_interval_seconds: p.thinking_interval_seconds,
    permission_request_limit: p.permission_request_limit,
    timeout_behavior: p.timeout_behavior,
    tts_enabled: p.voice.tts_enabled,
    voice_name: p.voice.voice_name ?? null,
    speech_rate: Math.round(p.voice.speech_rate * 100) / 100,
    spoken_consent_enabled: p.voice.spoken_consent_enabled,
  };
}

export function preferencesEqual(a: UserPreferences, b: UserPreferences): boolean {
  const x = editablePreferences(a);
  const y = editablePreferences(b);
  return (Object.keys(x) as (keyof typeof x)[]).every((k) => x[k] === y[k]);
}
