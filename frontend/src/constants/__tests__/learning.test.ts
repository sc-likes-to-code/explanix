import { describe, expect, it } from "vitest";

import { PACE_PRESETS, intervalForPace, maxWaitSeconds, stateMeta } from "@/constants/learning";

describe("CAIE timing", () => {
  it("computes T_max = T_interval × (N + 1)", () => {
    expect(maxWaitSeconds(45, 2)).toBe(135);
    expect(maxWaitSeconds(15, 1)).toBe(30);
    expect(maxWaitSeconds(120, 3)).toBe(480);
    expect(maxWaitSeconds(5, 1)).toBe(10);
    expect(maxWaitSeconds(300, 3)).toBe(1200);
  });

  it("uses the specified preset intervals", () => {
    expect(PACE_PRESETS.quick.seconds).toBe(15);
    expect(PACE_PRESETS.balanced.seconds).toBe(45);
    expect(PACE_PRESETS.patient.seconds).toBe(120);
  });

  it("keeps the custom interval only for the custom pace", () => {
    expect(intervalForPace("custom", 73)).toBe(73);
    expect(intervalForPace("balanced", 73)).toBe(45);
  });
});

describe("stateMeta", () => {
  it("does not claim to be listening while the microphone is off", () => {
    expect(stateMeta("LISTENING", true).label).toBe("Mic off");
    expect(stateMeta("LISTENING", false).label).toBe("Listening");
    // Other states are about the conversation, not the mic, and stay as they are.
    expect(stateMeta("THINKING", true).label).toBe("Thinking time");
  });
});
