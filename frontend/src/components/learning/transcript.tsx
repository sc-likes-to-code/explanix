"use client";

import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef } from "react";

import { cn } from "@/lib/utils";
import type { ConversationMessage } from "@/types/api";

const KIND_LABEL: Record<string, string> = {
  consent_request: "Asked permission",
  scaffold: "Hint",
  feedback: "",
  system: "",
  consent_reply: "Your answer",
};

/** Nearest ancestor that scrolls on its own (not the document). */
function scrollParent(el: HTMLElement | null): HTMLElement | null {
  for (let node = el?.parentElement; node && node !== document.body; node = node.parentElement) {
    const { overflowY } = getComputedStyle(node);
    if ((overflowY === "auto" || overflowY === "scroll") && node.scrollHeight > node.clientHeight) return node;
  }
  return null;
}

/** Live transcript: the learner's words in ink, Explanix in the margin. */
export function Transcript({
  messages,
  partial,
  className,
  emptyHint = "Your explanation will appear here as you speak.",
}: {
  messages: ConversationMessage[];
  partial?: string;
  className?: string;
  emptyHint?: string;
}) {
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // Scroll only the transcript's own scroll container. scrollIntoView would also
    // scroll the window, which on mobile (where the page itself scrolls) jumps the
    // learner past the voice controls whenever a message arrives.
    const box = scrollParent(end.current);
    box?.scrollTo({ top: box.scrollHeight, behavior: "smooth" });
  }, [messages.length, partial]);

  return (
    <div className={cn("flex flex-col gap-4", className)} aria-live="polite" aria-relevant="additions">
      {messages.length === 0 && !partial && <p className="text-body text-ink-faint">{emptyHint}</p>}
      <AnimatePresence initial={false}>
        {messages.map((m) => (
          <motion.div
            key={m.id}
            layout="position"
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.25 }}
            className={cn(m.role === "student" ? "pl-0" : "border-l-2 border-sky/50 pl-4")}
          >
            {m.role !== "student" && (
              <p className="mb-1 text-eyebrow text-sky">
                Explanix{KIND_LABEL[m.kind ?? ""] ? ` · ${KIND_LABEL[m.kind ?? ""]}` : ""}
              </p>
            )}
            {m.role === "student" && m.kind === "consent_reply" && <p className="mb-1 text-eyebrow text-ink-faint">Your answer</p>}
            <p className={cn("leading-relaxed", m.role === "student" ? "text-body-lg text-ink" : "text-body text-ink-soft")}>{m.text}</p>
          </motion.div>
        ))}
      </AnimatePresence>
      {partial && (
        <p className="text-body-lg text-ink-faint italic">
          {partial}
          <span className="ml-0.5 inline-block h-5 w-[2px] translate-y-1 animate-pulse bg-chalk" />
        </p>
      )}
      <div ref={end} />
    </div>
  );
}
