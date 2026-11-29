import { describe, expect, it } from "vitest";

import { formatClock, formatMinuteValue, formatSeconds, percent, relativeDay } from "@/lib/format";
import { safeNext } from "@/lib/navigation";

describe("safeNext", () => {
  it("allows same-origin paths", () => {
    expect(safeNext("/learn?topic=x")).toBe("/learn?topic=x");
  });
  it.each([null, "", "https://evil.com", "//evil.com", "/\\evil.com", "javascript:alert(1)", "/ok\n"])("rejects %j", (value) => {
    expect(safeNext(value)).toBe("/dashboard");
  });
});

describe("format", () => {
  it("formats seconds and clocks", () => {
    expect(formatSeconds(45)).toBe("45s");
    expect(formatSeconds(135)).toBe("2:15");
    expect(formatClock(3725)).toBe("1:02:05");
    expect(formatClock(65)).toBe("01:05");
    expect(percent(0.625)).toBe("63%");
  });
  it("does not mutate the reference date", () => {
    const now = new Date(2026, 10, 29, 15, 30);
    const before = now.getTime();
    expect(relativeDay(new Date(2026, 10, 28, 9).toISOString(), now)).toBe("Yesterday");
    expect(now.getTime()).toBe(before);
  });
});

describe("formatMinuteValue", () => {
  it.each([
    [0, "0"],
    [0.04, "<0.1"],
    [1, "1"],
    [2.46, "2.5"],
    [9.94, "9.9"],
    [12.4, "12"],
  ])("%s min -> %s", (minutes, expected) => {
    expect(formatMinuteValue(minutes)).toBe(expected);
  });
});
