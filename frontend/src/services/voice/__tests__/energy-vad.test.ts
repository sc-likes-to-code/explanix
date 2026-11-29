import { describe, expect, it } from "vitest";

import { EnergyVAD } from "@/services/voice/energy-vad";

describe("EnergyVAD", () => {
  const vad = () => new EnergyVAD({ threshold: 0.1, attackMs: 100, releaseMs: 500 });

  it("needs sustained voice before speech_start", () => {
    const v = vad();
    expect(v.process(0.5, 0)).toBeNull();
    expect(v.process(0.5, 50)).toBeNull();
    expect(v.process(0.5, 120)).toBe("speech_start");
    expect(v.speaking).toBe(true);
  });

  it("ignores short noise bursts", () => {
    const v = vad();
    v.process(0.5, 0);
    v.process(0.0, 50);
    expect(v.process(0.5, 120)).toBeNull();
  });

  it("ends speech only after the release window", () => {
    const v = vad();
    v.process(0.5, 0);
    v.process(0.5, 150);
    expect(v.process(0.01, 200)).toBeNull();
    expect(v.process(0.5, 400)).toBeNull(); // voice resumed: silence timer resets
    expect(v.process(0.01, 500)).toBeNull();
    expect(v.process(0.01, 1001)).toBe("speech_end");
    expect(v.speaking).toBe(false);
  });
});
