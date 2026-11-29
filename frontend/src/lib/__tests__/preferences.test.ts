import { describe, expect, it } from "vitest";

import { preferencesEqual } from "@/lib/preferences";
import type { UserPreferences } from "@/types/api";

const base: UserPreferences = {
  learning_pace: "balanced",
  thinking_interval_seconds: 45,
  permission_request_limit: 2,
  timeout_behavior: "continue_waiting",
  max_wait_seconds: 135,
  preferred_language: "en-US",
  voice: { tts_enabled: true, voice_name: null, speech_rate: 1, spoken_consent_enabled: true },
};

describe("preferencesEqual (settings dirty state)", () => {
  it("treats identical values as clean", () => {
    expect(preferencesEqual(base, structuredClone(base))).toBe(true);
  });

  it("ignores key order and server-derived fields", () => {
    // Same values, keys inserted in a different order, plus a different server-derived field.
    const { voice, preferred_language, ...timing } = base;
    const reordered: UserPreferences = { voice: { spoken_consent_enabled: true, speech_rate: 1, voice_name: null, tts_enabled: true }, preferred_language, ...timing, max_wait_seconds: 999 };
    expect(reordered.voice).toEqual(voice);
    expect(preferencesEqual(base, reordered)).toBe(true);
  });

  it("ignores slider floating-point noise", () => {
    const noisy = { ...base, voice: { ...base.voice, speech_rate: 1.0000000001 } };
    expect(preferencesEqual(base, noisy)).toBe(true);
  });

  it("detects every editable field", () => {
    const edits: Partial<UserPreferences>[] = [
      { preferred_language: "en-GB" },
      { learning_pace: "custom" },
      { thinking_interval_seconds: 30 },
      { permission_request_limit: 3 },
      { timeout_behavior: "skip_concept" },
      { voice: { ...base.voice, tts_enabled: false } },
      { voice: { ...base.voice, voice_name: "Daniel" } },
      { voice: { ...base.voice, speech_rate: 1.25 } },
      { voice: { ...base.voice, spoken_consent_enabled: false } },
    ];
    for (const edit of edits) expect(preferencesEqual(base, { ...base, ...edit })).toBe(false);
  });

  it("is clean again after reverting a change", () => {
    const changed = { ...base, thinking_interval_seconds: 120, learning_pace: "patient" as const };
    expect(preferencesEqual(base, changed)).toBe(false);
    expect(preferencesEqual(base, { ...changed, thinking_interval_seconds: 45, learning_pace: "balanced" })).toBe(true);
  });

  it("treats a missing voice name like the system default", () => {
    const undef = { ...base, voice: { ...base.voice, voice_name: undefined as unknown as null } };
    expect(preferencesEqual(base, undef)).toBe(true);
  });
});
