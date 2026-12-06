"use client";

import { ArrowRight, History, Mic, RotateCcw } from "lucide-react";
import Link from "next/link";

import { MasteryRing, SampleDataBanner, SessionRow, StatTile, TopicCard } from "@/components/dashboard/dashboard-parts";
import { PageContainer } from "@/components/layout/app-shell";
import { useAuth } from "@/components/layout/auth-provider";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { Reveal } from "@/components/ui/reveal";
import { useApi } from "@/hooks/use-api";
import { formatMinuteValue, greeting, percent } from "@/lib/format";
import { api, errorMessage } from "@/services/api-client";

function DashboardSkeleton() {
  return (
    <div className="space-y-6" aria-busy>
      <Skeleton className="h-12 w-2/3" />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {Array.from({ length: 4 }, (_, i) => (
          <Skeleton key={i} className="h-32" />
        ))}
      </div>
      <Skeleton className="h-72" />
    </div>
  );
}

export function DashboardView() {
  const { user } = useAuth();
  const { data, error, loading, reload } = useApi((signal) => api.dashboard(signal));
  const name = data?.display_name ?? user?.displayName ?? "there";

  return (
    <PageContainer>
      {loading && !data && <DashboardSkeleton />}
      {error && <ErrorState title="Couldn't load your dashboard" message={errorMessage(error)} onRetry={reload} />}
      {data && (
        <>
          <Reveal className="mb-10 flex flex-col gap-6 lg:flex-row lg:items-end lg:justify-between">
            <div>
              <p className="text-eyebrow text-chalk">{greeting()}</p>
              <h1 className="mt-2 text-h1">
                {name.split(" ")[0]}, what will you <span className="marker italic">explain</span> today?
              </h1>
            </div>
            <Button size="lg" asChild>
              <Link href="/learn">
                <Mic /> Start a new session
              </Link>
            </Button>
          </Reveal>

          {data.data_source === "sample" && <SampleDataBanner />}

          {data.continue_session && (
            <Reveal>
              <Card tone="inverse" className="mb-8 flex flex-col gap-5 p-6 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <p className="text-eyebrow text-marker">Continue learning</p>
                  <p className="mt-2 font-display text-[1.6rem] leading-tight">{data.continue_session.topic_name}</p>
                  <p className="mt-1 text-body text-[#c9c3b6]">
                    {data.continue_session.subject} · {data.continue_session.status === "paused" ? "paused" : "in progress"}
                  </p>
                </div>
                <Button variant="highlight" size="lg" asChild>
                  <Link href={`/session/${data.continue_session.id}`}>
                    Resume <ArrowRight />
                  </Link>
                </Button>
              </Card>
            </Reveal>
          )}

          <section aria-label="Learning statistics" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatTile label="Sessions completed" value={String(data.stats.sessions_completed)} hint={`${data.stats.streak_days}-day streak`} />
            <StatTile label="Minutes speaking" value={formatMinuteValue(data.stats.minutes_explaining)} hint="Spoken explanations only; typed ones aren't timed" />
            <StatTile label="Concepts explained" value={String(data.stats.concepts_explained)} hint="Across all topics, latest attempt each" />
            <StatTile
              label="Independent recall"
              value={percent(data.stats.independent_recall_rate)}
              hint={
                data.stats.concepts_explained > 0
                  ? `${Math.round(data.stats.independent_recall_rate * data.stats.concepts_explained)} of ${data.stats.concepts_explained} concepts you've explained, with no help`
                  : "Concepts explained with no help"
              }
            />
          </section>

          <div className="mt-8 grid gap-6 lg:grid-cols-[1.35fr_1fr]">
            <Card>
              <CardHeader>
                <CardTitle>Recent sessions</CardTitle>
                <Button variant="ghost" size="sm" asChild>
                  <Link href="/reports">All reports</Link>
                </Button>
              </CardHeader>
              <CardContent className="px-3 pt-2">
                {data.recent_sessions.length ? (
                  data.recent_sessions.map((s) => <SessionRow key={s.id} session={s} />)
                ) : (
                  <EmptyState icon={History} title="No sessions yet" description="Your sessions will appear here." />
                )}
              </CardContent>
            </Card>

            <div className="space-y-6">
              <Card>
                <CardHeader>
                  <CardTitle>Concept mastery</CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  {data.mastery.length === 0 && <p className="text-body text-ink-soft">Complete a session to see mastery by topic.</p>}
                  {data.mastery.map((m) => (
                    <div key={m.topic_id} className="flex items-center gap-4">
                      <MasteryRing value={m.mastery} />
                      <div className="min-w-0 flex-1">
                        <p className="text-label">{m.topic_name}</p>
                        <p className="text-caption text-ink-faint">
                          {m.subject} · {m.concepts_mastered}/{m.concepts_total} concepts mastered
                        </p>
                      </div>
                    </div>
                  ))}
                </CardContent>
              </Card>

              <Card tone="sunken">
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <RotateCcw className="size-4 text-chalk" aria-hidden /> Recommended revision
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-2">
                  {data.revision.length === 0 && <p className="text-body text-ink-soft">Nothing to revise — nice work.</p>}
                  {data.revision.map((r) => (
                    <Link key={`${r.topic_id}-${r.concept_id}`} href={`/learn?topic=${r.topic_id}`} className="flex items-center justify-between gap-3 rounded-xl bg-surface px-4 py-3 transition-shadow hover:shadow-sm">
                      <div>
                        <p className="text-label">{r.concept_name}</p>
                        <p className="text-caption text-ink-faint">{r.reason}</p>
                      </div>
                      <ArrowRight className="size-4 text-ink-faint" aria-hidden />
                    </Link>
                  ))}
                </CardContent>
              </Card>
            </div>
          </div>

          <section className="mt-12" aria-labelledby="topics-heading">
            <h2 id="topics-heading" className="mb-5 text-h2">
              Choose a subject
            </h2>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {data.topics.map((t) => (
                <TopicCard key={t.id} topic={t} href={`/learn?topic=${t.id}`} />
              ))}
            </div>
          </section>
        </>
      )}
    </PageContainer>
  );
}
