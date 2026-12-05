import {
  ArrowRight,
  BrainCircuit,
  Check,
  Ear,
  GraduationCap,
  Hand,
  Layers,
  LineChart,
  MessagesSquare,
  Mic,
  Minus,
  SearchCheck,
  ShieldCheck,
} from "lucide-react";
import Link from "next/link";

import { CaieExplainer } from "@/components/landing/caie-explainer";
import { Button } from "@/components/ui/button";
import { Eyebrow, Logo } from "@/components/ui/brand";
import { Reveal } from "@/components/ui/reveal";

function SectionHeading({ eyebrow, title, lead, light }: { eyebrow: string; title: React.ReactNode; lead?: string; light?: boolean }) {
  return (
    <Reveal className="max-w-2xl">
      <Eyebrow className={light ? "text-marker" : undefined}>{eyebrow}</Eyebrow>
      <h2 className={`mt-3 text-h1 ${light ? "text-[#f6f3ec]" : "text-ink"}`}>{title}</h2>
      {lead && <p className={`mt-4 text-body-lg ${light ? "text-[#c9c3b6]" : "text-ink-soft"}`}>{lead}</p>}
    </Reveal>
  );
}

/* 3 — Product introduction ---------------------------------------------------------------- */
export function Introduction() {
  return (
    <section className="border-y border-line bg-surface">
      <div className="mx-auto grid max-w-6xl gap-10 px-5 py-20 sm:px-8 lg:grid-cols-[1.3fr_1fr] lg:py-24">
        <Reveal>
          <p className="font-display text-[clamp(1.6rem,1.1rem+1.8vw,2.6rem)] leading-[1.15] tracking-[-0.02em] text-ink">
            “If you can&apos;t explain it simply, you don&apos;t understand it well enough” — so Explanix makes{" "}
            <span className="marker">explaining</span> the way you learn.
          </p>
        </Reveal>
        <Reveal delay={0.1} className="space-y-5 self-end">
          {[
            { icon: Mic, text: "You talk. No multiple choice, no typing answers into a box." },
            { icon: SearchCheck, text: "It checks your explanation against curated reference knowledge — not vibes." },
            { icon: Hand, text: "It asks before it helps, and it helps a little at a time." },
          ].map(({ icon: Icon, text }) => (
            <div key={text} className="flex gap-3">
              <Icon className="mt-0.5 size-5 shrink-0 text-chalk" aria-hidden />
              <p className="text-body text-ink-soft">{text}</p>
            </div>
          ))}
        </Reveal>
      </div>
    </section>
  );
}

/* 4 — How it works -------------------------------------------------------------------------- */
const STEPS = [
  { title: "Pick a concept", body: "Photosynthesis, Newton's laws, binary search — and how much thinking time you like." },
  { title: "Explain it aloud", body: "Teach it to Explanix as if it were a curious friend. Live transcript, no pressure." },
  { title: "It listens for gaps", body: "Missing steps and misconceptions are detected against reference knowledge." },
  { title: "Help, if you ask", body: "Stuck? Explanix asks first, then offers the smallest useful nudge." },
  { title: "Teach it back", body: "Re-explain in your own words. That's what turns help into understanding." },
];

export function HowItWorks() {
  return (
    <section id="how" className="mx-auto max-w-6xl scroll-mt-20 px-5 py-24 sm:px-8">
      <SectionHeading eyebrow="How it works" title="A conversation where you do the explaining." />
      <ol className="mt-14 grid gap-px overflow-hidden rounded-3xl border border-line bg-line sm:grid-cols-2 lg:grid-cols-5">
        {STEPS.map((step, i) => (
          <li key={step.title} className={`bg-paper ${i === STEPS.length - 1 ? "sm:col-span-2 lg:col-span-1" : ""}`}>
            <Reveal delay={i * 0.06} className="h-full p-6">
              <span className="font-display text-[2.75rem] leading-none text-chalk/80 [font-variation-settings:'opsz'_144]">{i + 1}</span>
              <p className="mt-5 text-h3">{step.title}</p>
              <p className="mt-2 text-body text-ink-soft">{step.body}</p>
            </Reveal>
          </li>
        ))}
      </ol>
    </section>
  );
}

/* 5 — Core features (the five pillars) --------------------------------------------------------- */
const PILLARS = [
  { icon: MessagesSquare, title: "Learn by teaching", body: "Explaining forces retrieval and organisation — the protégé effect, built into every session." },
  { icon: BrainCircuit, title: "Misconception intelligence", body: "Spots the classic wrong ideas (“plants eat soil”) and notices when you correct them yourself." },
  { icon: ShieldCheck, title: "Consent-based intervention", body: "Explanix asks before it helps, and quiet thinking is respected, not interrupted. Only when your full thinking time runs out does it explain — and you can turn that off." },
  { icon: Layers, title: "Progressive scaffolding", body: "A question, then a hint, then part of the idea — the full answer when you ask, or when your thinking time runs out." },
  { icon: LineChart, title: "Evidence-based mastery", body: "Reports separate independent recall from hint- and explanation-assisted understanding." },
];

export function Features() {
  return (
    <section className="bg-paper-deep/60">
      <div className="mx-auto max-w-6xl px-5 py-24 sm:px-8">
        <SectionHeading eyebrow="Five pillars" title="Built around how understanding actually forms." />
        <div className="mt-14 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {PILLARS.map(({ icon: Icon, title, body }, i) => (
            <Reveal key={title} delay={i * 0.05} className={i === 2 ? "lg:row-span-2" : undefined}>
              <article className={`h-full rounded-3xl border border-line p-6 ${i === 2 ? "bg-chalk text-primary-foreground" : "bg-surface"}`}>
                <span className={`grid size-11 place-items-center rounded-2xl ${i === 2 ? "bg-white/15" : "bg-chalk-soft text-chalk"}`}>
                  <Icon className="size-5" aria-hidden />
                </span>
                <h3 className="mt-6 text-h3">{title}</h3>
                <p className={`mt-2 text-body ${i === 2 ? "text-[#d9e7e0]" : "text-ink-soft"}`}>{body}</p>
                {i === 2 && (
                  <div className="mt-8 space-y-2 rounded-2xl bg-white/10 p-4 text-body">
                    <p className="text-eyebrow text-marker">The CAIE promise</p>
                    {["Asks permission first", "At most 1–3 requests, your choice", "Never treats silence as a yes", "“Help me” works any time"].map((t) => (
                      <p key={t} className="flex items-center gap-2 text-[#eef4f0]">
                        <Check className="size-4 text-marker" aria-hidden /> {t}
                      </p>
                    ))}
                  </div>
                )}
              </article>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  );
}

/* 6 — CAIE explanation --------------------------------------------------------------------------- */
export function CaieSection() {
  return (
    <section id="caie" className="scroll-mt-16 bg-ink text-[#f1ede4]">
      <div className="mx-auto max-w-6xl px-5 py-24 sm:px-8">
        <SectionHeading
          light
          eyebrow="Consent-Based Adaptive Intervention Engine"
          title={
            <>
              An AI that knows when to <span className="italic text-marker">stay quiet.</span>
            </>
          }
          lead="Silence often means thinking, not struggling. CAIE waits for your chosen interval, asks permission a limited number of times, and lets the backend — not the model — decide what is allowed."
        />
        <div className="mt-14">
          <CaieExplainer />
        </div>
      </div>
    </section>
  );
}

/* 7 — Learning methodology ----------------------------------------------------------------------- */
const LADDER = [
  { level: 1, name: "Socratic question", example: "“Where do you think the carbon in sugar comes from?”" },
  { level: 2, name: "Hint", example: "“Think about the gas we breathe out.”" },
  { level: 3, name: "Partial explanation", example: "“Plants absorb CO₂ through their leaves… how does that connect?”" },
  { level: 4, name: "Full explanation", example: "When you ask for the answer — or, by default, once your thinking time runs out." },
];

export function Methodology() {
  return (
    <section id="method" className="mx-auto grid max-w-6xl scroll-mt-20 gap-14 px-5 py-24 sm:px-8 lg:grid-cols-2">
      <div>
        <SectionHeading
          eyebrow="Learning methodology"
          title="Productive struggle, with a safety net you control."
          lead="Explanix combines three well-studied ideas: explaining to learn (the protégé effect), retrieval practice, and desirable difficulty. Help comes in the smallest useful dose, so the recall is still yours."
        />
        <Reveal delay={0.1} className="mt-8 flex flex-wrap gap-2">
          {["Protégé effect", "Retrieval practice", "Desirable difficulty", "Teach-back"].map((t) => (
            <span key={t} className="rounded-full border border-line-strong px-3 py-1.5 text-label text-ink-soft">
              {t}
            </span>
          ))}
        </Reveal>
      </div>
      <Reveal delay={0.1}>
        <ol className="relative space-y-3" aria-label="Scaffolding levels">
          {LADDER.map((rung) => (
            <li key={rung.level} className="flex gap-4 rounded-2xl border border-line bg-surface p-5 shadow-xs" style={{ marginLeft: `${(rung.level - 1) * 1.25}rem` }}>
              <span className="grid size-9 shrink-0 place-items-center rounded-full bg-sky-soft font-mono text-sm font-semibold text-sky">{rung.level}</span>
              <div>
                <p className="text-label text-ink">{rung.name}</p>
                <p className="mt-1 text-body text-ink-soft">{rung.example}</p>
              </div>
            </li>
          ))}
        </ol>
      </Reveal>
    </section>
  );
}

/* 8 — Differentiation ----------------------------------------------------------------------------- */
const COMPARE = [
  ["Who explains?", "The AI", "You do"],
  ["When you pause", "Fills the silence", "Waits — your interval"],
  ["Unrequested help", "Immediately", "Only after asking you"],
  ["How much help", "The full answer", "Smallest useful nudge"],
  ["Misconceptions", "Rarely surfaced", "Detected and tracked"],
  ["Progress", "A single score", "How each concept was understood"],
];

export function Differentiation() {
  return (
    <section className="border-y border-line bg-surface">
      <div className="mx-auto max-w-6xl px-5 py-24 sm:px-8">
        <SectionHeading eyebrow="Why it's different" title="Most AI tutors answer. Explanix listens." />
        <Reveal delay={0.08} className="mt-12 overflow-x-auto">
          <table className="w-full min-w-[560px] border-separate border-spacing-0 text-left">
            <thead>
              <tr>
                <th className="w-1/3 pb-4 text-label text-ink-faint" scope="col">
                  <span className="sr-only">Aspect</span>
                </th>
                <th className="w-1/3 pb-4 text-label text-ink-soft" scope="col">
                  Typical AI tutor
                </th>
                <th className="w-1/3 pb-4" scope="col">
                  <span className="inline-flex items-center gap-2 text-label text-chalk">
                    <GraduationCap className="size-4" aria-hidden /> Explanix
                  </span>
                </th>
              </tr>
            </thead>
            <tbody>
              {COMPARE.map(([aspect, typical, ours]) => (
                <tr key={aspect}>
                  <th scope="row" className="border-t border-line py-4 pr-4 text-label text-ink">
                    {aspect}
                  </th>
                  <td className="border-t border-line py-4 pr-4 text-body text-ink-soft">
                    <span className="inline-flex items-center gap-2">
                      <Minus className="size-4 text-ink-faint" aria-hidden /> {typical}
                    </span>
                  </td>
                  <td className="border-t border-line bg-chalk-soft/50 px-4 py-4 text-body text-ink">
                    <span className="inline-flex items-center gap-2">
                      <Check className="size-4 text-chalk" aria-hidden /> {ours}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Reveal>
      </div>
    </section>
  );
}

/* 9 — Final call to action ------------------------------------------------------------------------- */
export function FinalCta() {
  return (
    <section className="mx-auto max-w-6xl px-5 py-24 sm:px-8">
      <Reveal className="ruled relative overflow-hidden rounded-[2.5rem] border border-line bg-surface px-6 py-16 text-center shadow-md sm:px-12">
        <Ear className="mx-auto size-8 text-chalk" aria-hidden />
        <h2 className="mx-auto mt-6 max-w-2xl text-h1">
          Pick a concept. Explain it. <span className="marker">Find out what you know.</span>
        </h2>
        <p className="mx-auto mt-4 max-w-lg text-body-lg text-ink-soft">A session takes about ten minutes. Bring your voice and your own words.</p>
        <Button size="xl" className="mt-9" asChild>
          <Link href="/learn">
            Start your first session <ArrowRight />
          </Link>
        </Button>
      </Reveal>
    </section>
  );
}

/* 10 — Footer ----------------------------------------------------------------------------------------- */
export function Footer() {
  return (
    <footer className="border-t border-line">
      <div className="mx-auto flex max-w-6xl flex-col gap-6 px-5 py-10 sm:flex-row sm:items-center sm:justify-between sm:px-8">
        <div className="space-y-2">
          <Logo />
          <p className="text-caption text-ink-faint">Learn by teaching. Built for the Scaler × Wispr Flow Hackathon.</p>
        </div>
        <nav aria-label="Footer" className="flex flex-wrap gap-x-6 gap-y-2 text-label text-ink-soft">
          <a href="#how" className="hover:text-ink">How it works</a>
          <a href="#caie" className="hover:text-ink">Consent engine</a>
          <Link href="/dashboard" className="hover:text-ink">Dashboard</Link>
          <a href="https://github.com/sc-likes-to-code/explanix" className="hover:text-ink" rel="noreferrer" target="_blank">GitHub</a>
        </nav>
      </div>
    </footer>
  );
}
