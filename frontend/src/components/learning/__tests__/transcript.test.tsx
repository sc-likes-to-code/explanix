import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { Transcript } from "@/components/learning/transcript";
import type { ConversationMessage } from "@/types/api";

const msg = (i: number, role: "student" | "assistant" = "student"): ConversationMessage => ({
  id: `m${i}`,
  role,
  text: `Message ${i}`,
  kind: null,
  created_at: new Date(2026, 10, 29, 10, 0, i).toISOString(),
});

/** jsdom has no layout: give the scroll box a fixed geometry we control. */
function geometry(el: HTMLElement, { scrollHeight, clientHeight }: { scrollHeight: number; clientHeight: number }) {
  Object.defineProperty(el, "scrollHeight", { configurable: true, get: () => scrollHeight });
  Object.defineProperty(el, "clientHeight", { configurable: true, get: () => clientHeight });
}

describe("Transcript scrolling", () => {
  it("follows new messages inside its own box when the reader is at the bottom", () => {
    const pageScroll = vi.spyOn(window, "scrollTo").mockImplementation(() => undefined);
    const { rerender } = render(<Transcript messages={[msg(1)]} />);
    const box = screen.getByTestId("transcript-scroll");
    geometry(box, { scrollHeight: 1000, clientHeight: 300 });
    rerender(<Transcript messages={[msg(1), msg(2, "assistant")]} />);
    expect(box.scrollTop).toBe(1000);
    expect(pageScroll).not.toHaveBeenCalled(); // the page itself never moves
    pageScroll.mockRestore();
  });

  it("leaves a reader who scrolled up in place and offers a jump to new messages", async () => {
    const { rerender } = render(<Transcript messages={[msg(1), msg(2)]} />);
    const box = screen.getByTestId("transcript-scroll");
    geometry(box, { scrollHeight: 1000, clientHeight: 300 });
    box.scrollTop = 200; // reading older messages
    fireEvent.scroll(box);
    rerender(<Transcript messages={[msg(1), msg(2), msg(3, "assistant")]} />);
    expect(box.scrollTop).toBe(200);
    const jump = screen.getByRole("button", { name: /new messages/i });

    box.scrollTo = vi.fn();
    act(() => jump.click());
    expect(box.scrollTo).toHaveBeenCalledWith({ top: 1000, behavior: "smooth" });
    await waitFor(() => expect(screen.queryByRole("button", { name: /new messages/i })).not.toBeInTheDocument());
  });

  it("resumes following once the reader scrolls back to the bottom", () => {
    const { rerender } = render(<Transcript messages={[msg(1)]} />);
    const box = screen.getByTestId("transcript-scroll");
    geometry(box, { scrollHeight: 1000, clientHeight: 300 });
    box.scrollTop = 100;
    fireEvent.scroll(box);
    box.scrollTop = 700; // back at the bottom
    fireEvent.scroll(box);
    geometry(box, { scrollHeight: 1200, clientHeight: 300 });
    rerender(<Transcript messages={[msg(1), msg(2)]} />);
    expect(box.scrollTop).toBe(1200);
  });
});
