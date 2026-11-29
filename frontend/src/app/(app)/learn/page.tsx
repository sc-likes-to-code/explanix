import type { Metadata } from "next";
import { Suspense } from "react";

import { LearnSetup } from "@/components/learning/learn-setup";
import { LoadingState } from "@/components/ui/feedback";

export const metadata: Metadata = { title: "New session" };

export default function LearnPage() {
  return (
    <Suspense fallback={<LoadingState className="min-h-[60vh]" />}>
      <LearnSetup />
    </Suspense>
  );
}
