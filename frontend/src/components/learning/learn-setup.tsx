"use client";

import { ArrowRight, Mic } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { TopicCard } from "@/components/dashboard/dashboard-parts";
import { PageContainer, PageHeader } from "@/components/layout/app-shell";
import { TimingSettings, TimingSummary, type TimingValue } from "@/components/learning/timing-settings";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ErrorState, Skeleton } from "@/components/ui/feedback";
import { useApi } from "@/hooks/use-api";
import { api, errorMessage } from "@/services/api-client";
import type { TopicSummary, UserPreferences } from "@/types/api";

export function LearnSetup() {
  const router = useRouter();
  const params = useSearchParams();
  const { data, error, loading, reload } = useApi(
    async (signal) => {
      const [topics, prefs] = await Promise.all([api.listTopics(signal), api.getPreferences(signal)]);
      return { topics, prefs };
    },
    [],
  );

  return (
    <PageContainer>
      <PageHeader eyebrow="New session" title="What will you teach?" description="Pick a topic and how much thinking time you'd like. You can change these defaults in Settings." />
      {loading && !data && (
        <div className="grid gap-4 sm:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-48" />
          ))}
        </div>
      )}
      {error && <ErrorState title="Couldn't load topics" message={errorMessage(error)} onRetry={reload} />}
      {data && <SetupForm topics={data.topics} prefs={data.prefs} initialTopic={params.get("topic")} onStarted={(id) => router.push(`/session/${id}`)} />}
    </PageContainer>
  );
}

function SetupForm({
  topics,
  prefs,
  initialTopic,
  onStarted,
}: {
  topics: TopicSummary[];
  prefs: UserPreferences;
  initialTopic: string | null;
  onStarted: (id: string) => void;
}) {
  const [topicId, setTopicId] = useState<string | null>(topics.some((t) => t.id === initialTopic) ? initialTopic : (topics[0]?.id ?? null));
  const [timing, setTiming] = useState<TimingValue>({
    learning_pace: prefs.learning_pace,
    thinking_interval_seconds: prefs.thinking_interval_seconds,
    permission_request_limit: prefs.permission_request_limit,
    timeout_behavior: prefs.timeout_behavior,
  });
  const [starting, setStarting] = useState(false);
  // The summary card's Begin button sits below every option on small screens;
  // until it scrolls into view, a sticky bar offers the same action.
  const beginRef = useRef<HTMLButtonElement>(null);
  const [beginVisible, setBeginVisible] = useState(true);
  useEffect(() => {
    const el = beginRef.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver(([entry]) => setBeginVisible(entry.isIntersecting), { rootMargin: "0px 0px -80px 0px" });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  async function start() {
    if (!topicId) return;
    setStarting(true);
    try {
      const session = await api.createSession({ topic_id: topicId, settings: timing });
      onStarted(session.id);
    } catch (err) {
      toast.error("Couldn't start the session", { description: errorMessage(err) });
      setStarting(false);
    }
  }

  const topic = topics.find((t) => t.id === topicId);

  // Arrow keys move the choice, like the pace selector (radio-group pattern).
  function onTopicKeyDown(e: React.KeyboardEvent) {
    const keys = ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End"];
    if (!keys.includes(e.key) || topics.length === 0) return;
    e.preventDefault();
    const index = topics.findIndex((t) => t.id === topicId);
    let nextIndex: number;
    if (e.key === "Home") nextIndex = 0;
    else if (e.key === "End") nextIndex = topics.length - 1;
    else {
      const delta = e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 1;
      nextIndex = (index + delta + topics.length) % topics.length;
    }
    const next = topics[nextIndex];
    setTopicId(next.id);
    document.getElementById(`topic-${next.id}`)?.focus();
  }

  return (
    <div className="grid gap-8 pb-24 xl:grid-cols-[1fr_360px] xl:pb-0">
      <div className="space-y-10">
        <section aria-labelledby="topic-heading">
          <h2 id="topic-heading" className="mb-4 text-h3">
            1 · Subject and topic
          </h2>
          <div role="radiogroup" aria-labelledby="topic-heading" onKeyDown={onTopicKeyDown} className="grid gap-4 sm:grid-cols-3">
            {topics.map((t, i) => (
              <TopicCard
                key={t.id}
                id={`topic-${t.id}`}
                topic={t}
                selected={t.id === topicId}
                tabIndex={t.id === topicId || (!topicId && i === 0) ? 0 : -1}
                onSelect={() => setTopicId(t.id)}
              />
            ))}
          </div>
        </section>
        <section aria-labelledby="timing-heading">
          <h2 id="timing-heading" className="mb-4 text-h3">
            2 · Thinking time
          </h2>
          <Card className="p-6">
            <TimingSettings value={timing} onChange={setTiming} />
          </Card>
        </section>
      </div>

      <aside className="xl:sticky xl:top-8 xl:self-start">
        <Card tone="ruled" className="p-6">
          <p className="text-eyebrow text-chalk">Your session</p>
          <p className="mt-2 font-display text-[1.75rem] leading-tight">{topic?.name ?? "Choose a topic"}</p>
          {topic && <p className="mt-1 text-body text-ink-soft">{topic.subject} · {topic.concept_count} concepts · ~{topic.estimated_minutes} min</p>}
          <div className="my-6 h-px bg-line" />
          <TimingSummary value={timing} />
          <Button ref={beginRef} size="xl" className="mt-8 w-full" onClick={start} loading={starting} disabled={!topicId}>
            <Mic /> Begin explaining <ArrowRight />
          </Button>
          <p className="mt-3 text-center text-caption text-ink-faint">You&apos;ll be asked for microphone access. Audio is never stored.</p>
        </Card>
      </aside>

      {!beginVisible && topic && (
        <div className="pointer-events-none fixed inset-x-0 bottom-20 z-30 flex justify-center px-4 lg:bottom-6 lg:pl-[248px] xl:hidden">
          <Button size="lg" className="pointer-events-auto w-full max-w-md shadow-lg" onClick={start} loading={starting}>
            <Mic />
            <span className="truncate">Begin explaining · {topic.name}</span>
          </Button>
        </div>
      )}
    </div>
  );
}
