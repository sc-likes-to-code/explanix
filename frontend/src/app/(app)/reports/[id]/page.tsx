import type { Metadata } from "next";
import { Suspense } from "react";

import { ReportView } from "@/components/reports/report-view";
import { LoadingState } from "@/components/ui/feedback";

export const metadata: Metadata = { title: "Session report" };
// Signed-in content resolves in the browser; see app/(app)/layout.tsx.
export const instant = false;

export default function ReportPage() {
  return (
    <Suspense fallback={<LoadingState label="Preparing your report…" className="min-h-[60vh]" />}>
      <ReportView />
    </Suspense>
  );
}
