"use client";

import { motion } from "motion/react";
import { useId } from "react";

import { cn } from "@/lib/utils";

interface Option<T extends string | number> {
  value: T;
  label: string;
  hint?: string;
}

/** Accessible segmented control (radio group semantics, arrow-key navigation). */
export function Segmented<T extends string | number>({
  options,
  value,
  onChange,
  label,
  className,
  size = "md",
}: {
  options: Option<T>[];
  value: T;
  onChange: (value: T) => void;
  label: string;
  className?: string;
  size?: "md" | "lg";
}) {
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
      className={cn("relative grid rounded-2xl bg-paper-deep p-1", className)}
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
              selected ? "text-ink" : "text-ink-soft hover:text-ink",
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
            {option.hint && <span className="mt-0.5 text-caption text-ink-faint tabular">{option.hint}</span>}
          </button>
        );
      })}
    </div>
  );
}
