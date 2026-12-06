"use client";

import { AnimatePresence, motion } from "motion/react";

import { stateMeta, TONE_CLASSES } from "@/constants/learning";
import { cn } from "@/lib/utils";
import type { PresentationState } from "@/types/api";

export function StatePill({ state, micOff, className }: { state: PresentationState; micOff?: boolean; className?: string }) {
  const meta = stateMeta(state, micOff);
  const tone = TONE_CLASSES[meta.tone];
  // No "live" pulse when nothing is being listened to.
  const live = state !== "PAUSED" && state !== "COMPLETED" && !(micOff && state === "LISTENING");
  return (
    <span className={cn("inline-flex items-center gap-2 rounded-full px-3 py-1.5 text-label", tone.soft, tone.text, className)}>
      <span className="relative flex size-2">
        {live && <span className={cn("absolute inline-flex size-full animate-ping rounded-full opacity-50", tone.dot)} />}
        <span className={cn("relative inline-flex size-2 rounded-full", tone.dot)} />
      </span>
      {meta.label}
    </span>
  );
}

/** Big state headline under the orb: label + calm guidance line. */
export function StateHeadline({ state, micOff }: { state: PresentationState; micOff?: boolean }) {
  const meta = stateMeta(state, micOff);
  return (
    <div className="min-h-[4.5rem] text-center" aria-live="polite">
      <AnimatePresence mode="wait">
        <motion.div
          key={`${state}-${meta.label}`}
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -6 }}
          transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
        >
          <p className="text-h2">{meta.label}</p>
          <p className="mt-1 text-body text-ink-soft">{meta.hint}</p>
        </motion.div>
      </AnimatePresence>
    </div>
  );
}
