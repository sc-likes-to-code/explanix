import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ConsentCard } from "@/components/intervention/consent-card";

describe("ConsentCard", () => {
  const base = { prompt: "Would a hint help?", attempt: 1, attemptLimit: 2, elapsedSeconds: 45, remainingSeconds: 90, maxWaitSeconds: 135 };

  it("asks permission and offers yes and no", () => {
    const onYes = vi.fn();
    const onNo = vi.fn();
    render(<ConsentCard {...base} onYes={onYes} onNo={onNo} />);
    expect(screen.getByRole("dialog", { name: "Would a hint help?" })).toBeInTheDocument();
    expect(screen.getByText("Request 1 of 2")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /yes, help me/i }));
    fireEvent.click(screen.getByRole("button", { name: /no, i'll try/i }));
    expect(onYes).toHaveBeenCalledOnce();
    expect(onNo).toHaveBeenCalledOnce();
  });

  it("tells the learner that silence means no", () => {
    render(<ConsentCard {...base} onYes={() => {}} onNo={() => {}} />);
    expect(screen.getByText(/staying quiet means no/i)).toBeInTheDocument();
  });

  it("disables both choices while a response is in flight", () => {
    render(<ConsentCard {...base} busy onYes={() => {}} onNo={() => {}} />);
    for (const b of screen.getAllByRole("button")) expect(b).toBeDisabled();
  });
});
