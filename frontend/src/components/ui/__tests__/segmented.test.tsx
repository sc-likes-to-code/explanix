import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { Segmented } from "@/components/ui/segmented";

const OPTIONS = [
  { value: "quick", label: "Quick", hint: "15s" },
  { value: "balanced", label: "Balanced", hint: "45s" },
  { value: "patient", label: "Patient", hint: "120s" },
];

function Harness({ tone }: { tone?: "light" | "dark" }) {
  const [value, setValue] = useState("balanced");
  return <Segmented label="Pace" value={value} onChange={setValue} options={OPTIONS} tone={tone} />;
}

describe("Segmented", () => {
  it("on a dark surface, the selected option uses dark ink on the light thumb", () => {
    render(<Harness tone="dark" />);
    const selected = screen.getByRole("radio", { name: /balanced/i });
    expect(selected).toHaveAttribute("aria-checked", "true");
    // Regression: the light "unselected" colour used to win over the selected one.
    expect(selected.className).toContain("text-ink");
    expect(selected.className).not.toContain("text-[#e9e4d8]");
    const idle = screen.getByRole("radio", { name: /quick/i });
    expect(idle.className).toContain("text-[#e9e4d8]");
    expect(idle.className).not.toMatch(/(^|\s)text-ink(\s|$)/);
    // Focus ring that is visible on the dark surface.
    expect(selected.className).toContain("focus-visible:outline-marker");
  });

  it("keeps light-surface colours by default", () => {
    render(<Harness />);
    expect(screen.getByRole("radio", { name: /quick/i }).className).toContain("text-ink-soft");
    expect(screen.getByRole("radio", { name: /balanced/i }).className).toContain("text-ink");
  });

  it("supports arrow-key selection with roving focus", () => {
    render(<Harness tone="dark" />);
    const group = screen.getByRole("radiogroup", { name: "Pace" });
    fireEvent.keyDown(group, { key: "ArrowRight" });
    const patient = screen.getByRole("radio", { name: /patient/i });
    expect(patient).toHaveAttribute("aria-checked", "true");
    expect(patient).toHaveAttribute("tabindex", "0");
    expect(patient.className).toContain("text-ink");
  });
});
