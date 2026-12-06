import { ArrowUpRight, Atom, BookOpen, Binary, Clock, Leaf } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import Link from "next/link";

import { subjectAccent } from "@/constants/learning";
import { formatMinutes, percent, relativeDay } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { SessionSummary, TopicSummary } from "@/types/api";

export const SUBJECT_ICON: Record<string, LucideIcon> = { Biology: Leaf, Physics: Atom, "Computer Science": Binary };

export function StatTile({ label, value, hint, className }: { label: string; value: string; hint?: string; className?: string }) {
  return (
    <div className={cn("rounded-2xl border border-line bg-surface p-5", className)}>
      <p className="text-label text-ink-soft">{label}</p>
      <p className="mt-3 font-display text-[2.2rem] leading-none tracking-[-0.03em] text-ink tabular-nums">{value}</p>
      {hint && <p className="mt-2 text-caption text-ink-faint">{hint}</p>}
    </div>
  );
}

export function MasteryRing({ value, size = 56, stroke = 6, className }: { value: number; size?: number; stroke?: number; className?: string }) {
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className={className} role="img" aria-label={`Mastery ${percent(value)}`}>
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--paper-deep)" strokeWidth={stroke} />
      <circle
        cx={size / 2}
        cy={size / 2}
        r={r}
        fill="none"
        stroke={value >= 0.75 ? "var(--chalk)" : value >= 0.5 ? "var(--marker)" : "var(--coral)"}
        strokeWidth={stroke}
        strokeLinecap="round"
        strokeDasharray={`${c * value} ${c}`}
        transform={`rotate(-90 ${size / 2} ${size / 2})`}
      />
      <text x="50%" y="50%" dominantBaseline="central" textAnchor="middle" className="fill-ink font-mono text-[11px] font-semibold">
        {Math.round(value * 100)}
      </text>
    </svg>
  );
}

/**
 * A topic as a link (`href`) or as one option of a single-choice picker
 * (`onSelect`). As an option it is a `role="radio"`; the parent supplies the
 * `radiogroup`, arrow-key handling and the roving `tabIndex`.
 */
export function TopicCard({
  topic,
  selected,
  onSelect,
  href,
  id,
  tabIndex,
}: {
  topic: TopicSummary;
  selected?: boolean;
  onSelect?: () => void;
  href?: string;
  id?: string;
  tabIndex?: number;
}) {
  const accent = subjectAccent(topic.accent);
  const Icon = SUBJECT_ICON[topic.subject] ?? BookOpen;
  const body = (
    <>
      <div className="flex items-start justify-between">
        <span className={cn("grid size-11 place-items-center rounded-2xl", accent.soft, accent.text)}>
          <Icon className="size-5" aria-hidden />
        </span>
        <span className="text-caption text-ink-faint capitalize">{topic.difficulty}</span>
      </div>
      <p className={cn("mt-5 text-eyebrow", accent.text)}>{topic.subject}</p>
      <p className="mt-1.5 text-h3">{topic.name}</p>
      <p className="mt-1.5 line-clamp-2 text-body text-ink-soft">{topic.description}</p>
      <div className="mt-4 flex items-center gap-3 text-caption text-ink-faint">
        <span className="inline-flex items-center gap-1">
          <Clock className="size-3.5" aria-hidden /> ~{topic.estimated_minutes} min
        </span>
        <span>· {topic.concept_count} concepts</span>
      </div>
    </>
  );
  const cls = cn(
    "block h-full rounded-2xl border bg-surface p-5 text-left transition-[border-color,box-shadow,transform] duration-200 hover:-translate-y-0.5 hover:shadow-md",
    selected ? "border-chalk ring-4 ring-chalk/12" : "border-line",
  );
  if (href) return <Link href={href} className={cls}>{body}</Link>;
  return (
    <button
      type="button"
      id={id}
      role="radio"
      aria-checked={!!selected}
      tabIndex={tabIndex}
      onClick={onSelect}
      className={cn(cls, "w-full focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-chalk")}
    >
      {body}
    </button>
  );
}

export function SessionRow({ session }: { session: SessionSummary }) {
  const Icon = SUBJECT_ICON[session.subject] ?? BookOpen;
  const href = session.is_sample ? undefined : session.status === "completed" ? `/reports/${session.id}` : `/session/${session.id}`;
  const content = (
    <>
      <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-paper-deep text-ink-soft">
        <Icon className="size-4" aria-hidden />
      </span>
      <div className="min-w-0 flex-1">
        <p className="truncate text-label text-ink">{session.topic_name}</p>
        <p className="text-caption text-ink-faint">
          {relativeDay(session.started_at)} · {formatMinutes(session.duration_seconds)}
          {session.status !== "completed" && <span className="ml-1 text-chalk">· in progress</span>}
        </p>
      </div>
      <span className="hidden text-caption text-ink-soft sm:block">
        {session.concepts_independent}/{session.concepts_total} independent
      </span>
      {href && <ArrowUpRight className="size-4 text-ink-faint transition-colors group-hover:text-ink" aria-hidden />}
    </>
  );
  const cls = "group flex items-center gap-4 rounded-xl px-3 py-3 transition-colors";
  return href ? (
    <Link href={href} className={cn(cls, "hover:bg-paper")}>
      {content}
    </Link>
  ) : (
    <div className={cls}>{content}</div>
  );
}

export function SampleDataBanner() {
  return (
    <div className="mb-8 flex flex-col gap-1 rounded-2xl border border-dashed border-marker bg-marker-soft/50 px-5 py-4 sm:flex-row sm:items-center sm:gap-3">
      <span className="text-eyebrow text-[#7a4f00]">Sample data</span>
      <p className="text-body text-ink-soft">You haven&apos;t completed a session yet — the figures below are illustrative and not saved anywhere.</p>
    </div>
  );
}
