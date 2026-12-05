"use client";

import { Check, Clock, Hand, Lightbulb, VolumeX } from "lucide-react";
import { motion } from "motion/react";
import { useState } from "react";

import { Segmented } from "@/components/ui/segmented";
import { PACE_PRESETS, maxWaitSeconds } from "@/constants/learning";
import { formatSeconds } from "@/lib/format";

type Pace = keyof typeof PACE_PRESETS;

const RULES = [
  { icon: Lightbulb, said: "“Yes” · “Help me”", outcome: "A hint — the smallest one that could work.", grant: true },
  { icon: Check, said: "“Just tell me the answer”", outcome: "Direct explanation. You asked.", grant: true },
  { icon: Hand, said: "“No” · “Wait” · “Let me try”", outcome: "Explanix goes quiet and keeps listening.", grant: false },
  { icon: VolumeX, said: "Silence", outcome: "Keeps waiting — silence never answers “yes”. If it lasts until the final timer, your timeout setting decides.", grant: false },
];

/** Interactive illustration of the CAIE timer: T_max = T_interval × (N + 1). */
export function CaieExplainer() {
  const [pace, setPace] = useState<Pace>("balanced");
  const [limit, setLimit] = useState(2);
  const interval = PACE_PRESETS[pace].seconds;
  const total = maxWaitSeconds(interval, limit);
  const checkpoints = Array.from({ length: limit }, (_, i) => interval * (i + 1));

  return (
    <div className="grid gap-10 lg:grid-cols-[1.1fr_1fr]">
      <div className="rounded-3xl border border-white/10 bg-white/[0.04] p-6 sm:p-8">
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <p className="mb-2 text-label text-[#c9c3b6]">Thinking interval</p>
            <Segmented
              label="Thinking interval"
              value={pace}
              onChange={setPace}
              options={(Object.keys(PACE_PRESETS) as Pace[]).map((p) => ({ value: p, label: PACE_PRESETS[p].label, hint: `${PACE_PRESETS[p].seconds}s` }))}
              tone="dark"
              size="lg"
            />
          </div>
          <div>
            <p className="mb-2 text-label text-[#c9c3b6]">Permission requests</p>
            <Segmented
              label="Permission requests"
              value={limit}
              onChange={setLimit}
              options={[1, 2, 3].map((n) => ({ value: n, label: String(n), hint: n === 1 ? "ask once" : `ask ${n}×` }))}
              tone="dark"
              size="lg"
            />
          </div>
        </div>

        <div className="mt-10">
          <div className="relative h-3 rounded-full bg-white/10">
            <motion.div className="absolute inset-y-0 left-0 rounded-full bg-gradient-to-r from-chalk to-marker" initial={false} animate={{ width: "100%" }} />
            {checkpoints.map((t) => (
              <motion.div key={`${pace}-${limit}-${t}`} initial={{ scale: 0 }} animate={{ scale: 1 }} className="absolute top-1/2 size-5 -translate-x-1/2 -translate-y-1/2 rounded-full border-[3px] border-ink bg-marker" style={{ left: `${(t / total) * 100}%` }} />
            ))}
            <div className="absolute top-1/2 right-0 size-5 translate-x-1/2 -translate-y-1/2 rounded-full border-[3px] border-ink bg-[#e9e4d8]" />
          </div>
          <div className="relative mt-3 h-12 text-caption text-[#c9c3b6]">
            <span className="absolute left-0">
              0s<span className="hidden sm:inline"> · you go quiet</span>
            </span>
            {checkpoints.map((t, i) => (
              <span key={t} className="absolute -translate-x-1/2 text-center whitespace-nowrap" style={{ left: `${(t / total) * 100}%` }}>
                <span className="block tabular text-marker">{formatSeconds(t)}</span>ask #{i + 1}
              </span>
            ))}
            <span className="absolute right-0 text-right">
              <span className="block tabular text-[#f1ede4]">{formatSeconds(total)}</span>T<sub>max</sub>
            </span>
          </div>
        </div>

        <div className="mt-6 flex flex-wrap items-baseline gap-x-3 gap-y-1 rounded-2xl bg-black/25 px-5 py-4 font-mono text-sm text-[#e9e4d8]">
          <span className="text-[#c9c3b6]">T_max = T_interval × (N + 1)</span>
          <span>=</span>
          <span className="tabular">
            {interval}s × ({limit} + 1) = <span className="text-marker">{total}s</span>
          </span>
        </div>
      </div>

      <ul className="space-y-3" aria-label="How learner responses are interpreted">
        {RULES.map(({ icon: Icon, said, outcome, grant }) => (
          <li key={said} className="flex gap-4 rounded-2xl border border-white/10 p-4">
            <span className={`grid size-10 shrink-0 place-items-center rounded-full ${grant ? "bg-marker text-ink" : "bg-white/10 text-[#e9e4d8]"}`}>
              <Icon className="size-4" aria-hidden />
            </span>
            <div>
              <p className="text-label text-[#f1ede4]">{said}</p>
              <p className="mt-1 text-body text-[#c9c3b6]">{outcome}</p>
            </div>
          </li>
        ))}
        <li className="flex items-start gap-2 px-1 pt-2 text-caption text-[#a9a294]">
          <Clock className="mt-0.5 size-3.5 shrink-0" aria-hidden />
          <span>
            At T<sub>max</sub>, your timeout setting applies. By default Explanix explains the concept automatically — or choose to keep listening, or to move on and revisit it later.
          </span>
        </li>
      </ul>
    </div>
  );
}
