"use client";

import { ArrowRight, Check, CircleAlert, Hand, Lightbulb, MessageCircleQuestion, Mic, X } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";

import { MasteryRing, StatTile } from "@/components/dashboard/dashboard-parts";
import { PageContainer } from "@/components/layout/app-shell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorState, Skeleton } from "@/components/ui/feedback";
import { Reveal } from "@/components/ui/reveal";
import { ASSISTANCE_LEVEL_LABEL, OUTCOME_META } from "@/constants/learning";
import { useApi } from "@/hooks/use-api";
import { formatMinutes, percent } from "@/lib/format";
import { cn } from "@/lib/utils";
import { api, errorMessage, isNotFound } from "@/services/api-client";
import type { ConceptOutcome, LearningReport, TopicDetail } from "@/types/api";

const OUTCOME_ORDER: ConceptOutcome[] = ["independent", "self_corrected", "hint_assisted", "explanation_assisted", "needs_revision", "not_covered"];

export function ReportView() {
  const { id } = useParams<{ id: string }>();
  const { data, error, loading, reload } = useApi(
    async (signal) => {
      const report = await api.report(id, signal);
      const topic = await api.getTopic(report.topic_id, signal).catch(() => null);
      return { report, topic };
    },
    [id],
  );

  return (
    <PageContainer>
      {loading && !data && (
        <div className="space-y-6">
          <Skeleton className="h-14 w-2/3" />
          <Skeleton className="h-40" />
          <Skeleton className="h-72" />
        </div>
      )}
      {error && (
        <div className="space-y-6">
          <ErrorState
            title={isNotFound(error) ? "Report not found" : "Couldn't load this report"}
            message={isNotFound(error) ? "This report doesn't exist or isn't yours. Your sessions are listed under Reports." : errorMessage(error)}
            onRetry={isNotFound(error) ? undefined : reload}
          />
          <div className="flex gap-3">
            <Button variant="outline" asChild>
              <Link href="/dashboard">Back to dashboard</Link>
            </Button>
            <Button variant="ghost" asChild>
              <Link href="/reports">All reports</Link>
            </Button>
          </div>
        </div>
      )}
      {data && <Report report={data.report} topic={data.topic} />}
    </PageContainer>
  );
}

function Report({ report, topic }: { report: LearningReport; topic: TopicDetail | null }) {
  const pointText = new Map(topic?.concepts.flatMap((c) => c.expected_points.map((p) => [p.id, p.text] as const)) ?? []);
  const conceptName = new Map(topic?.concepts.map((c) => [c.id, c.name] as const) ?? []);
  const iv = report.interventions;
  const autoExplained = iv.auto_explanations ?? 0;
  const levels = Object.entries(iv.assistance_levels).filter(([, n]) => n > 0);
  const total = report.concepts.length || 1;

  return (
    <>
      <Reveal className="mb-10">
        <p className="text-eyebrow text-chalk">
          Session report · {report.subject}
          {report.status !== "completed" && <span className="ml-2 text-[#8a5a00]">(session still open — provisional)</span>}
        </p>
        <h1 className="mt-2 text-h1">{report.topic_name}</h1>
        <p className="mt-2 text-body-lg text-ink-soft">
          {report.speaking_seconds > 0 ? `${formatMinutes(report.speaking_seconds)} spoken aloud` : "No spoken time (typed only)"} in a{" "}
          {formatMinutes(report.duration_seconds)} session · {report.outcome_counts.independent ?? 0} of {report.concepts.length} concepts in this topic explained without help
        </p>
      </Reveal>

      {/* outcome strip */}
      <Card className="mb-8 p-6">
        <div className="flex flex-col gap-6 md:flex-row md:items-center">
          <div className="flex items-center gap-6">
            <MasteryRing value={report.conceptual_correctness} size={88} stroke={8} />
            <div>
              <p className="text-label">Conceptual correctness</p>
              <p className="text-caption text-ink-faint">How accurate your explanations were</p>
            </div>
          </div>
          <div className="flex items-center gap-6">
            <MasteryRing value={report.concept_completeness} size={88} stroke={8} />
            <div>
              <p className="text-label">Completeness</p>
              <p className="text-caption text-ink-faint">How many key ideas you covered</p>
            </div>
          </div>
        </div>
        <div className="mt-6">
          <div className="flex h-3 overflow-hidden rounded-full bg-paper-deep" role="img" aria-label="Outcome distribution">
            {OUTCOME_ORDER.map((o) =>
              report.outcome_counts[o] ? <div key={o} className={OUTCOME_META[o].className} style={{ width: `${(report.outcome_counts[o] / total) * 100}%` }} /> : null,
            )}
          </div>
          <ul className="mt-4 flex flex-wrap gap-x-5 gap-y-2">
            {OUTCOME_ORDER.filter((o) => report.outcome_counts[o]).map((o) => (
              <li key={o} className="flex items-center gap-2 text-caption text-ink-soft">
                <span className={cn("size-2.5 rounded-full", OUTCOME_META[o].className)} aria-hidden />
                {OUTCOME_META[o].label} · {report.outcome_counts[o]}
              </li>
            ))}
          </ul>
        </div>
      </Card>

      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <section aria-labelledby="concepts-heading" className="space-y-4">
          <h2 id="concepts-heading" className="text-h2">
            Concept by concept
          </h2>
          {report.concepts.map((c) => (
            <Card key={c.concept_id} className="p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="text-h3">{c.name}</p>
                  <p className="mt-1 text-caption text-ink-faint">
                    correctness {percent(c.correctness)} · completeness {percent(c.completeness)}
                    {c.assistance_levels.length > 0 && <> · help: {c.assistance_levels.map((l) => ASSISTANCE_LEVEL_LABEL[l]).join(", ")}</>}
                  </p>
                </div>
                <span className={cn("rounded-full px-3 py-1 text-caption font-medium", OUTCOME_META[c.outcome].className)}>{OUTCOME_META[c.outcome].label}</span>
              </div>
              {(c.covered_points.length > 0 || c.missing_points.length > 0) && (
                <ul className="mt-4 space-y-1.5">
                  {c.covered_points.map((p) => (
                    <li key={p} className="flex gap-2 text-body">
                      <Check className="mt-1 size-4 shrink-0 text-chalk" aria-label="Covered" />
                      <span>{pointText.get(p) ?? p}</span>
                    </li>
                  ))}
                  {c.missing_points.map((p) => (
                    <li key={p} className="flex gap-2 text-body text-ink-soft">
                      <X className="mt-1 size-4 shrink-0 text-coral" aria-label="Not yet covered" />
                      <span>{pointText.get(p) ?? p}</span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          ))}
        </section>

        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>How help was given</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-2 gap-3">
                <StatTile label="Asked permission" value={String(iv.consent_requests)} />
                <StatTile label="You said yes" value={String(iv.granted)} />
                <StatTile label="You said no or wait" value={String(iv.declined)} />
                <StatTile label="No answer — kept waiting" value={String(iv.unanswered ?? 0)} />
                <StatTile
                  label="You asked directly"
                  value={String(iv.direct_requests)}
                  className={autoExplained > 0 ? undefined : "col-span-2"}
                />
                {autoExplained > 0 && <StatTile label="Explained when time ran out" value={String(autoExplained)} />}
              </div>
              {levels.length > 0 && (
                <ul className="mt-4 space-y-1.5 text-body">
                  {levels.map(([level, n]) => (
                    <li key={level} className="flex justify-between">
                      <span className="text-ink-soft">{ASSISTANCE_LEVEL_LABEL[Number(level)] ?? `Level ${level}`}</span>
                      <span className="tabular">{n}</span>
                    </li>
                  ))}
                </ul>
              )}
              <p className="mt-4 flex items-start gap-2 text-caption text-ink-faint">
                <Hand className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                {autoExplained > 0
                  ? `Help was given when you said yes or asked for it, and ${autoExplained === 1 ? "once" : `${autoExplained} times`} automatically when your thinking time ran out (your "When the time is up" setting).`
                  : "Help was only ever given after you said yes or asked for it."}
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <CircleAlert className="size-4 text-coral" aria-hidden /> Misconceptions
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              {report.misconceptions.length === 0 && <p className="text-body text-ink-soft">None detected this session.</p>}
              {report.misconceptions.map((m, i) => (
                <div key={i} className="rounded-xl bg-paper px-4 py-3">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-caption text-ink-faint">{conceptName.get(m.concept_id) ?? m.concept_id}</p>
                    <span className={cn("text-caption font-medium", m.resolved ? "text-chalk" : "text-coral")}>{m.resolved ? "Corrected by you" : "Still open"}</span>
                  </div>
                  <p className="mt-1 text-body text-ink-soft line-through decoration-coral/50">{m.statement}</p>
                  <p className="mt-1 text-body">{m.correction}</p>
                </div>
              ))}
            </CardContent>
          </Card>

          {report.suggested_next && (
            <Card tone="inverse" className="p-6">
              <p className="text-eyebrow text-marker">Suggested next</p>
              <p className="mt-2 text-body text-[#e6e1d6]">{report.suggested_next.reason}</p>
              {report.suggested_next.focus_concept_ids.length > 0 && (
                <ul className="mt-3 flex flex-wrap gap-2">
                  {report.suggested_next.focus_concept_ids.map((cid) => (
                    <li key={cid} className="rounded-full bg-white/10 px-3 py-1 text-caption">
                      {conceptName.get(cid) ?? cid}
                    </li>
                  ))}
                </ul>
              )}
              <Button variant="highlight" className="mt-5" asChild>
                <Link href={`/learn?topic=${report.suggested_next.topic_id}`}>
                  <Mic /> Explain it again <ArrowRight />
                </Link>
              </Button>
            </Card>
          )}

          <div className="flex items-start gap-2 rounded-2xl bg-paper-deep/70 p-4 text-caption text-ink-soft">
            {report.concepts.some((c) => c.outcome === "hint_assisted") ? (
              <Lightbulb className="mt-0.5 size-3.5 shrink-0" aria-hidden />
            ) : (
              <MessageCircleQuestion className="mt-0.5 size-3.5 shrink-0" aria-hidden />
            )}
            Scores come from comparing your explanation with each topic&apos;s key points. They describe this session, not your ability.
          </div>
        </div>
      </div>
    </>
  );
}
