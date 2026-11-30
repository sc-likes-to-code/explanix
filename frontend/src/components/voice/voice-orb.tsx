"use client";

import { Mic, MicOff, Pause, Sparkles, Volume2 } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";

import { STATE_META } from "@/constants/learning";
import { cn } from "@/lib/utils";
import type { PresentationState } from "@/types/api";

const ORB_COLORS: Record<PresentationState, { core: string; ring: string; glow: string }> = {
  LISTENING: { core: "var(--chalk)", ring: "var(--chalk)", glow: "rgb(31 92 74 / 0.18)" },
  TEACH_BACK: { core: "var(--chalk)", ring: "var(--chalk)", glow: "rgb(31 92 74 / 0.18)" },
  THINKING: { core: "#c48a14", ring: "var(--marker)", glow: "rgb(243 182 63 / 0.22)" },
  REQUESTING_CONSENT: { core: "#c48a14", ring: "var(--marker)", glow: "rgb(243 182 63 / 0.28)" },
  WAITING_AGAIN: { core: "#c48a14", ring: "var(--marker)", glow: "rgb(243 182 63 / 0.18)" },
  ASSISTING: { core: "var(--sky)", ring: "var(--sky)", glow: "rgb(47 111 176 / 0.2)" },
  AI_SPEAKING: { core: "var(--sky)", ring: "var(--sky)", glow: "rgb(47 111 176 / 0.24)" },
  PAUSED: { core: "var(--slate)", ring: "var(--line-strong)", glow: "rgba(0, 0, 0, 0)" },
  COMPLETED: { core: "var(--ink)", ring: "var(--line-strong)", glow: "rgba(0, 0, 0, 0)" },
};

/** Rounded so server- and client-rendered SVG coordinates are identical (avoids hydration mismatches). */
const round2 = (n: number) => Math.round(n * 100) / 100;

/**
 * The large microphone interaction area. Radial bars show live mic level;
 * the colour and ring motion communicate whose turn it is.
 */
export function VoiceOrb({
  state,
  bars,
  micActive,
  speaking,
  onToggle,
  disabled,
  size = 260,
}: {
  state: PresentationState;
  bars: number[];
  micActive: boolean;
  speaking: boolean;
  onToggle?: () => void;
  disabled?: boolean;
  size?: number;
}) {
  const colors = ORB_COLORS[state];
  const meta = STATE_META[state];
  const r = size / 2;
  const inner = size * 0.3;
  const thinking = state === "THINKING" || state === "WAITING_AGAIN" || state === "REQUESTING_CONSENT";
  const aiVoice = state === "AI_SPEAKING" || state === "ASSISTING";

  const Icon = state === "PAUSED" ? Pause : aiVoice ? (state === "AI_SPEAKING" ? Volume2 : Sparkles) : micActive ? Mic : MicOff;

  return (
    <div className="relative grid place-items-center" style={{ width: size, height: size }}>
      {/* soft glow */}
      <motion.div
        aria-hidden
        className="absolute inset-[12%] rounded-full blur-2xl"
        animate={{ backgroundColor: colors.glow, scale: speaking ? 1.08 : 1 }}
        transition={{ duration: 0.4 }}
      />

      {/* breathing ring while the learner is thinking: an unhurried rhythm, not a countdown */}
      <AnimatePresence>
        {thinking && (
          <motion.div
            aria-hidden
            key="breath"
            className="absolute rounded-full border-2"
            style={{ inset: size * 0.12, borderColor: colors.ring }}
            initial={{ opacity: 0, scale: 0.9 }}
            animate={{ opacity: [0.15, 0.45, 0.15], scale: [0.96, 1.04, 0.96] }}
            exit={{ opacity: 0 }}
            transition={{ duration: 5, repeat: Infinity, ease: "easeInOut" }}
          />
        )}
      </AnimatePresence>

      {/* ripples while the AI speaks */}
      <AnimatePresence>
        {state === "AI_SPEAKING" &&
          [0, 1, 2].map((i) => (
            <motion.div
              aria-hidden
              key={`ripple-${i}`}
              className="absolute rounded-full border"
              style={{ inset: size * 0.2, borderColor: colors.ring }}
              initial={{ opacity: 0.5, scale: 1 }}
              animate={{ opacity: 0, scale: 1.55 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 2.4, repeat: Infinity, delay: i * 0.8, ease: "easeOut" }}
            />
          ))}
      </AnimatePresence>

      {/* radial level bars */}
      <svg aria-hidden className="absolute inset-0" viewBox={`0 0 ${size} ${size}`}>
        {bars.map((v, i) => {
          const angle = (i / bars.length) * Math.PI * 2 - Math.PI / 2;
          const start = inner + 14;
          const len = 6 + v * size * 0.17;
          return (
            <line
              key={i}
              x1={round2(r + Math.cos(angle) * start)}
              y1={round2(r + Math.sin(angle) * start)}
              x2={round2(r + Math.cos(angle) * (start + len))}
              y2={round2(r + Math.sin(angle) * (start + len))}
              stroke={colors.ring}
              strokeOpacity={micActive ? 0.25 + v * 0.75 : 0.18}
              strokeWidth={3}
              strokeLinecap="round"
              style={{ transition: "all 90ms linear" }}
            />
          );
        })}
      </svg>

      <motion.button
        type="button"
        onClick={onToggle}
        disabled={disabled}
        aria-pressed={micActive}
        aria-label={micActive ? "Turn microphone off" : "Turn microphone on"}
        className={cn(
          "relative z-10 grid place-items-center rounded-full text-white shadow-lg",
          "focus-visible:outline-4 focus-visible:outline-offset-4 disabled:cursor-not-allowed",
        )}
        style={{ width: inner * 2, height: inner * 2 }}
        animate={{ backgroundColor: colors.core, scale: speaking ? 1.05 : 1 }}
        whileHover={disabled ? undefined : { scale: 1.04 }}
        whileTap={disabled ? undefined : { scale: 0.97 }}
        transition={{ type: "spring", stiffness: 300, damping: 22 }}
      >
        <AnimatePresence mode="wait">
          <motion.span
            key={`${Icon.displayName ?? state}-${micActive}`}
            initial={{ opacity: 0, scale: 0.7 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0, scale: 0.7 }}
            transition={{ duration: 0.18 }}
          >
            <Icon className="size-9" strokeWidth={1.8} />
          </motion.span>
        </AnimatePresence>
      </motion.button>
      <span className="sr-only" aria-live="polite">
        {meta.label}
      </span>
    </div>
  );
}

/** Compact horizontal waveform (transcript header, landing preview). */
export function Waveform({ bars, tone = "chalk", className }: { bars: number[]; tone?: "chalk" | "sky" | "marker"; className?: string }) {
  const color = { chalk: "bg-chalk", sky: "bg-sky", marker: "bg-marker" }[tone];
  return (
    <div aria-hidden className={cn("flex h-8 items-center gap-[3px]", className)}>
      {bars.map((v, i) => (
        <span key={i} className={cn("w-[3px] rounded-full transition-[height] duration-100", color)} style={{ height: `${12 + v * 88}%`, opacity: 0.35 + v * 0.65 }} />
      ))}
    </div>
  );
}
