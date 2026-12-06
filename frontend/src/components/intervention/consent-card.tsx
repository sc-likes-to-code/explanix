"use client";

import { Hand, Lightbulb, Mic } from "lucide-react";
import { motion } from "motion/react";
import { useEffect, useRef } from "react";

import { Button } from "@/components/ui/button";
import { formatSeconds } from "@/lib/format";
import { cn } from "@/lib/utils";

export interface ConsentCardProps {
  prompt: string;
  attempt: number;
  attemptLimit: number;
  elapsedSeconds: number;
  remainingSeconds: number;
  maxWaitSeconds: number;
  spokenConsent?: boolean;
  busy?: boolean;
  onYes: () => void;
  onNo: () => void;
  className?: string;
  /** Static rendering for marketing previews (no live region, no autofocus). */
  preview?: boolean;
}

/**
 * The permission request. Design intent: an invitation, not an interruption.
 * Both choices carry equal visual weight-class; "No, I'll try" is never
 * styled as the lesser or "dismiss" option.
 */
export function ConsentCard({
  prompt,
  attempt,
  attemptLimit,
  elapsedSeconds,
  remainingSeconds,
  maxWaitSeconds,
  spokenConsent = true,
  busy,
  onYes,
  onNo,
  className,
  preview,
}: ConsentCardProps) {
  const progress = Math.min(1, elapsedSeconds / Math.max(1, maxWaitSeconds));
  const ref = useRef<HTMLElement>(null);
  // A live request must be seen: bring it (and its answer buttons) into view
  // when it appears, even if the surrounding column has scrolled.
  useEffect(() => {
    if (preview) return;
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    ref.current?.scrollIntoView?.({ block: "nearest", behavior: reduce ? "auto" : "smooth" });
  }, [preview]);
  return (
    <motion.section
      ref={ref}
      role={preview ? undefined : "dialog"}
      aria-modal={false}
      aria-labelledby={preview ? undefined : "consent-title"}
      // A preview is server-rendered visible; its container handles the entrance.
      initial={preview ? false : { opacity: 0, y: 16, scale: 0.98 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, y: 10, scale: 0.98 }}
      transition={{ duration: 0.32, ease: [0.22, 1, 0.36, 1] }}
      className={cn("relative overflow-hidden rounded-3xl border border-marker/50 bg-surface p-5 shadow-md sm:p-6", className)}
    >
      <div aria-hidden className="absolute inset-x-0 top-0 h-1 bg-marker-soft">
        <div className="h-full bg-marker transition-[width] duration-1000 ease-linear" style={{ width: `${progress * 100}%` }} />
      </div>

      <div className="flex items-start gap-3">
        <span className="grid size-10 shrink-0 place-items-center rounded-full bg-marker-soft text-[#8a5a00]">
          <Lightbulb className="size-5" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-caption text-ink-soft">
            <span className="text-eyebrow text-[#8a5a00]">
              Request {attempt} of {attemptLimit}
            </span>
            <span className="tabular">thinking {formatSeconds(elapsedSeconds)}</span>
            <span className="tabular">· {formatSeconds(remainingSeconds)} of thinking time left</span>
          </div>
          <p id={preview ? undefined : "consent-title"} className="mt-2 font-display text-[1.3rem] leading-snug text-ink">
            {prompt}
          </p>
        </div>
      </div>

      <div className="mt-5 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
        <Button variant="highlight" size="lg" onClick={onYes} disabled={busy} tabIndex={preview ? -1 : undefined}>
          <Lightbulb /> Yes, help me
        </Button>
        <Button variant="outline" size="lg" onClick={onNo} disabled={busy} tabIndex={preview ? -1 : undefined}>
          <Hand /> No, I&apos;ll try
        </Button>
      </div>

      {spokenConsent && (
        <p className="mt-3 flex items-center justify-center gap-1.5 text-caption text-ink-faint">
          <Mic className="size-3.5" aria-hidden /> Or just say “yes”, “no”, or “wait”. Staying quiet means no.
        </p>
      )}
    </motion.section>
  );
}
