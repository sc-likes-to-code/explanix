"use client";

import { FileText, Mic } from "lucide-react";
import Link from "next/link";

import { SessionRow } from "@/components/dashboard/dashboard-parts";
import { PageContainer, PageHeader } from "@/components/layout/app-shell";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { useApi } from "@/hooks/use-api";
import { api, errorMessage } from "@/services/api-client";

export default function ReportsPage() {
  const { data, error, loading, reload } = useApi((signal) => api.listSessions(signal));
  const completed = data?.filter((s) => s.status === "completed") ?? [];
  const open = data?.filter((s) => s.status !== "completed") ?? [];

  return (
    <PageContainer>
      <PageHeader eyebrow="Reports" title="Your learning record" description="Every session you finish gets a report: what you explained alone, where you asked for help, and what to revise." />
      {loading && !data && <Skeleton className="h-80" />}
      {error && <ErrorState title="Couldn't load your sessions" message={errorMessage(error)} onRetry={reload} />}
      {data && data.length === 0 && (
        <EmptyState
          icon={FileText}
          title="No reports yet"
          description="Finish your first session to see a report here."
          action={
            <Button asChild>
              <Link href="/learn">
                <Mic /> Start a session
              </Link>
            </Button>
          }
        />
      )}
      {open.length > 0 && (
        <section className="mb-8" aria-labelledby="open-heading">
          <h2 id="open-heading" className="mb-3 text-h3">
            In progress
          </h2>
          <Card className="p-3">
            {open.map((s) => (
              <SessionRow key={s.id} session={s} />
            ))}
          </Card>
        </section>
      )}
      {completed.length > 0 && (
        <section aria-labelledby="done-heading">
          <h2 id="done-heading" className="mb-3 text-h3">
            Completed
          </h2>
          <Card className="p-3">
            {completed.map((s) => (
              <SessionRow key={s.id} session={s} />
            ))}
          </Card>
        </section>
      )}
    </PageContainer>
  );
}
