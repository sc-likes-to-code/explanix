import { Suspense } from "react";

import { AppShell } from "@/components/layout/app-shell";
import { LoadingState } from "@/components/ui/feedback";

// The shell reads the pathname and auth state, which only exist at request
// time, so it streams in behind a Suspense boundary.
export default function AppLayout({ children }: LayoutProps<"/">) {
  return (
    <Suspense fallback={<LoadingState className="min-h-dvh" />}>
      <AppShell>{children}</AppShell>
    </Suspense>
  );
}
