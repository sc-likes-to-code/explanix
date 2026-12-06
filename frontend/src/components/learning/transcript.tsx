"use client";

import { ArrowDown } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef, useState } from "react";

import { ASSISTANCE_LEVEL_LABEL } from "@/constants/learning";
import { cn } from "@/lib/utils";
import type { ConversationMessage } from "@/types/api";

const KIND_LABEL: Record<string, string> = {
  consent_request: "Asked permission",
  // Same names as the concept panel and report, so one turn has one label.
  scaffold_socratic: ASSISTANCE_LEVEL_LABEL[1],
  scaffold_hint: ASSISTANCE_LEVEL_LABEL[2],
  scaffold_partial: ASSISTANCE_LEVEL_LABEL[3],
  scaffold_full: ASSISTANCE_LEVEL_LABEL[4],
  scaffold: "Help", // older messages, recorded before the level was
  feedback: "",
  system: "",
  consent_reply: "Your answer",
};

/** Within this many px of the bottom counts as "following the conversation". */
const FOLLOW_THRESHOLD_PX = 72;

/**
 * Live transcript: the learner's words in ink, Explanix in the margin.
 *
 * The component owns its scroll container, so only the message list moves —
 * never the page, and never the panel heading. New messages are followed only
 * while the reader is already at the bottom; if they have scrolled up to
 * re-read, they are left in place and offered a "New messages" button.
 */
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
  const box = useRef<HTMLDivElement>(null);
  const [following, setFollowing] = useState(true);
  const [seenCount, setSeenCount] = useState(messages.length);

  function onScroll() {
    const el = box.current;
    if (!el) return;
    const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight < FOLLOW_THRESHOLD_PX;
    setFollowing(atBottom);
    if (atBottom) setSeenCount(messages.length);
  }

  function jumpToLatest() {
    const el = box.current;
    if (!el) return;
    el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
    setFollowing(true);
    setSeenCount(messages.length);
  }

  useEffect(() => {
    const el = box.current;
    if (!el || !following) return;
    // Instant, not smooth: a smooth programmatic scroll emits intermediate
    // scroll events that would read as "the reader scrolled away". New
    // messages already fade in, so the jump is not jarring.
    el.scrollTop = el.scrollHeight;
  }, [messages.length, partial, following]);

  const unseen = !following && messages.length > seenCount;

  return (
    <div className={cn("relative flex min-h-0 flex-col", className)}>
      <div
        ref={box}
        onScroll={onScroll}
        className="ruled min-h-0 flex-1 overflow-y-auto overscroll-contain bg-local px-5 pt-4 pb-6 sm:px-6"
        data-testid="transcript-scroll"
      >
        <div className="flex flex-col gap-4" aria-live="polite" aria-relevant="additions">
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
                  // Each part stays on one line; on a narrow column the kind drops
                  // below "Explanix" as a whole instead of breaking mid-label.
                  <p className="mb-1 flex flex-wrap gap-x-1.5 text-eyebrow text-sky">
                    <span className="whitespace-nowrap">Explanix</span>
                    {KIND_LABEL[m.kind ?? ""] && <span className="whitespace-nowrap">· {KIND_LABEL[m.kind ?? ""]}</span>}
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
        </div>
      </div>
      <AnimatePresence>
        {unseen && (
          <motion.button
            type="button"
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 8 }}
            onClick={jumpToLatest}
            className="absolute bottom-3 left-1/2 inline-flex -translate-x-1/2 items-center gap-1.5 rounded-full bg-ink px-3.5 py-1.5 text-caption text-paper shadow-lg"
          >
            <ArrowDown className="size-3.5" aria-hidden /> New messages
          </motion.button>
        )}
      </AnimatePresence>
    </div>
  );
}
