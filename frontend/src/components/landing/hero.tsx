"use client";

import { ArrowRight, BookOpen, CircleAlert } from "lucide-react";
import { motion } from "motion/react";
import Link from "next/link";

import { ConsentCard } from "@/components/intervention/consent-card";
import { StatePill } from "@/components/learning/state-indicator";
import { Button } from "@/components/ui/button";
import { VoiceOrb } from "@/components/voice/voice-orb";

const PREVIEW_BARS = [0.1, 0.18, 0.3, 0.22, 0.12, 0.08, 0.05, 0.04, 0.06, 0.1, 0.16, 0.24, 0.2, 0.14, 0.09, 0.05, 0.04, 0.05, 0.08, 0.14, 0.22, 0.28, 0.2, 0.12];
/** Inline custom properties for the CSS entrance in globals.css (.hero-in / .hero-rise). */
const d = (delay: number, rise = 14) => ({ "--delay": `${delay}s`, "--rise": `${rise}px` }) as React.CSSProperties;

export function Hero() {
  return (
    <section className="relative overflow-hidden">
      <div aria-hidden className="pointer-events-none absolute inset-0 paper-grain opacity-60" />
      <div className="relative mx-auto grid max-w-6xl items-center gap-14 px-5 pt-10 pb-20 sm:px-8 lg:grid-cols-[1.05fr_1fr] lg:pt-20 lg:pb-28">
        <div>
          <p style={d(0, 8)} className="hero-in inline-flex items-center gap-2 rounded-full border border-line bg-surface/70 px-3 py-1.5 text-label text-ink-soft">
            <span className="size-1.5 rounded-full bg-chalk" /> A voice-first learning companion
          </p>
          <h1 style={d(0.05)} className="hero-rise mt-6 text-display text-ink">
            Learn by <span className="marker italic">teaching.</span>
          </h1>
          <p style={d(0.12)} className="hero-rise mt-6 max-w-xl text-body-lg text-ink-soft">
            Explain a concept out loud, in your own words. Explanix listens for what you understand, notices what&apos;s
            missing or mistaken — asks before stepping in while you think, and follows your timeout setting when time
            runs out.
          </p>
          <div style={d(0.2)} className="hero-in mt-9 flex flex-wrap items-center gap-3">
            <Button size="xl" asChild>
              <Link href="/learn">
                Start explaining <ArrowRight />
              </Link>
            </Button>
            <Button size="xl" variant="outline" asChild>
              <a href="#how">See how it works</a>
            </Button>
          </div>
          <p style={d(0.35, 0)} className="hero-in mt-6 text-caption text-ink-faint">
            Explanix asks before it helps. Your thinking time is yours.
          </p>
        </div>

        {/* Product preview: a real composition of the session components, rendered statically. */}
        <div style={d(0.15, 24)} className="hero-in relative mx-auto w-full max-w-[520px] space-y-4" aria-label="Preview of a learning session" role="img">
          <div className="ruled rounded-[2rem] border border-line bg-surface p-5 shadow-lg sm:p-7">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <span className="grid size-9 place-items-center rounded-xl bg-[#e5f1e9] text-subject-leaf">
                  <BookOpen className="size-4" />
                </span>
                <div>
                  <p className="text-eyebrow text-ink-faint">Biology</p>
                  <p className="text-label text-ink">Photosynthesis</p>
                </div>
              </div>
              <StatePill state="THINKING" />
            </div>
            <div className="mt-3 grid place-items-center">
              <VoiceOrb state="THINKING" bars={PREVIEW_BARS} micActive speaking={false} size={190} disabled />
            </div>
            <div style={d(0.9, 6)} className="hero-in mt-2 flex justify-center">
              <div className="inline-flex items-center gap-2 rounded-full border border-coral/25 bg-surface px-3 py-1.5 text-caption text-coral shadow-xs">
                <CircleAlert className="size-3.5 shrink-0" /> Misconception caught: “food from the soil”
              </div>
            </div>
            <div className="mt-4 space-y-2 rounded-2xl bg-paper/80 p-4">
              <p className="text-body text-ink">
                Plants take in <span className="marker">carbon dioxide</span> and <span className="marker">water</span>, and use
                light to make <span className="marker">glucose</span>. The oxygen comes from… um…
              </p>
            </div>
          </div>

          <div style={d(0.7)} className="hero-in mx-auto w-[96%]">
            <motion.div animate={{ y: [0, -4, 0] }} transition={{ duration: 6, repeat: Infinity, ease: "easeInOut" }}>
              <ConsentCard preview prompt="Take your time. Would you like a small hint, or keep thinking?" attempt={1} attemptLimit={2} elapsedSeconds={45} remainingSeconds={90} maxWaitSeconds={135} spokenConsent={false} onYes={() => {}} onNo={() => {}} className="p-4 sm:p-5 [&_p.font-display]:text-[1.05rem]" />
            </motion.div>
          </div>
        </div>
      </div>
    </section>
  );
}
