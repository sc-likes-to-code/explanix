import { AlertCircle, Check, CircleDot } from "lucide-react";

import { ASSISTANCE_LEVEL_LABEL } from "@/constants/learning";
import { percent } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { ConceptProgress } from "@/types/api";

export function ConceptProgressList({ concepts }: { concepts: ConceptProgress[] }) {
  return (
    <ol className="space-y-3">
      {concepts.map((c, i) => {
        const done = c.completeness >= 0.7;
        return (
          <li key={c.concept_id} className={cn("rounded-xl p-3 transition-colors", c.is_current && "bg-chalk-soft/70")}>
            <div className="flex items-center gap-3">
              <span
                className={cn(
                  "grid size-6 shrink-0 place-items-center rounded-full text-[0.7rem] font-semibold",
                  done ? "bg-chalk text-white" : c.is_current ? "bg-surface text-chalk ring-2 ring-chalk" : "bg-paper-deep text-ink-faint",
                )}
              >
                {done ? <Check className="size-3.5" aria-hidden /> : c.is_current ? <CircleDot className="size-3.5" aria-hidden /> : i + 1}
              </span>
              <span className={cn("min-w-0 flex-1 truncate text-label", c.is_current ? "text-ink" : "text-ink-soft")}>{c.name}</span>
              <span className="text-caption text-ink-faint tabular">{percent(c.completeness)}</span>
            </div>
            <div className="mt-2 ml-9 h-1.5 overflow-hidden rounded-full bg-paper-deep" role="progressbar" aria-label={`${c.name} completeness`} aria-valuenow={Math.round(c.completeness * 100)} aria-valuemin={0} aria-valuemax={100}>
              <div className={cn("h-full rounded-full transition-[width] duration-500", done ? "bg-chalk" : "bg-chalk/60")} style={{ width: `${c.completeness * 100}%` }} />
            </div>
            {(c.has_open_misconception || c.max_assistance_level) && (
              <div className="mt-2 ml-9 flex flex-wrap gap-1.5">
                {c.has_open_misconception && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-coral-soft px-2 py-0.5 text-caption text-coral">
                    <AlertCircle className="size-3" aria-hidden /> Misconception to revisit
                  </span>
                )}
                {c.max_assistance_level && (
                  <span className="rounded-full bg-sky-soft px-2 py-0.5 text-caption text-sky">
                    {ASSISTANCE_LEVEL_LABEL[c.max_assistance_level]}
                  </span>
                )}
              </div>
            )}
          </li>
        );
      })}
    </ol>
  );
}
