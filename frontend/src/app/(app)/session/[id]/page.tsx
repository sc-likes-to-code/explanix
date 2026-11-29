import type { Metadata } from "next";
import { Suspense } from "react";

import { LiveSession } from "@/components/learning/live-session";
import { LoadingState } from "@/components/ui/feedback";

export const metadata: Metadata = { title: "Learning session" };

export default function SessionPage() {
  return (
    <Suspense fallback={<LoadingState label="Opening your session…" className="min-h-[70vh]" />}>
      <LiveSession />
    </Suspense>
  );
}
