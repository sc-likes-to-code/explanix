"use client";

import { motion } from "motion/react";
import { useId } from "react";

import { cn } from "@/lib/utils";

interface Option<T extends string | number> {
  value: T;
  label: string;
  hint?: string;
}

/**
 * Colours for both states, per surface. The selected thumb is always a light
 * surface, so its text is always dark ink; on a dark surface only the
 * unselected options switch to light text. Keeping this here (rather than
 * overriding from outside with descendant selectors) is what keeps the
 * selected label readable.
 */
const TONES = {
  light: {
    track: "bg-paper-deep",
    idle: "text-ink-soft hover:text-ink",
    idleHint: "text-ink-faint",
    focus: "focus-visible:outline-chalk",
  },
  dark: {
    track: "bg-white/10",
    idle: "text-[#e9e4d8] hover:text-white hover:bg-white/5",
    idleHint: "text-[#b9b2a4]",
    focus: "focus-visible:outline-marker",
  },
} as const;

/** Accessible segmented control (radio group semantics, arrow-key navigation). */
export function Segmented<T extends string | number>({
  options,
  value,
  onChange,
  label,
  className,
  size = "md",
  tone = "light",
}: {
  options: Option<T>[];
  value: T;
  onChange: (value: T) => void;
  label: string;
  className?: string;
  size?: "md" | "lg";
  /** Surface the control sits on. */
  tone?: keyof typeof TONES;
}) {
  const colors = TONES[tone];
  const id = useId();
  const index = options.findIndex((o) => o.value === value);

  function onKeyDown(e: React.KeyboardEvent) {
    if (!["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(e.key)) return;
    e.preventDefault();
    const delta = e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 1;
    const next = options[(index + delta + options.length) % options.length];
    onChange(next.value);
    document.getElementById(`${id}-${next.value}`)?.focus();
  }

  return (
    <div
      role="radiogroup"
      aria-label={label}
      onKeyDown={onKeyDown}
      className={cn("relative grid rounded-2xl p-1", colors.track, className)}
      style={{ gridTemplateColumns: `repeat(${options.length}, minmax(0, 1fr))` }}
    >
      {options.map((option) => {
        const selected = option.value === value;
        return (
          <button
            key={String(option.value)}
            id={`${id}-${option.value}`}
            type="button"
            role="radio"
            aria-checked={selected}
            tabIndex={selected ? 0 : -1}
            onClick={() => onChange(option.value)}
            className={cn(
              "relative z-10 flex flex-col items-center justify-center rounded-xl px-3 text-center transition-colors",
              size === "lg" ? "min-h-16 py-2.5" : "min-h-10 py-1.5",
              colors.focus,
              selected ? "text-ink" : colors.idle,
            )}
          >
            {selected && (
              <motion.span
                layoutId={`${id}-thumb`}
                className="absolute inset-0 -z-10 rounded-xl bg-surface shadow-sm"
                transition={{ type: "spring", stiffness: 500, damping: 40 }}
              />
            )}
            <span className="text-label">{option.label}</span>
            {option.hint && (
              <span className={cn("mt-0.5 text-caption tabular", selected ? "text-ink-soft" : colors.idleHint)}>{option.hint}</span>
            )}
          </button>
        );
      })}
    </div>
  );
}
