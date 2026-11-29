import type { Metadata } from "next";
import { Suspense } from "react";

import { LiveSession } from "@/components/learning/live-session";
import { LoadingState } from "@/components/ui/feedback";

export const metadata: Metadata = { title: "Learning session" };
// Signed-in content resolves in the browser; see app/(app)/layout.tsx.
export const instant = false;

export default function SessionPage() {
  return (
    <Suspense fallback={<LoadingState label="Opening your session…" className="min-h-[70vh]" />}>
      <LiveSession />
    </Suspense>
  );
}
