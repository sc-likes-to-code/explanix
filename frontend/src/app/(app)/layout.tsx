import type { Metadata } from "next";
import { Suspense } from "react";

import { AppShell } from "@/components/layout/app-shell";
import { LoadingState } from "@/components/ui/feedback";

// Everything under (app) is behind client-side auth: the Supabase session lives
// in the browser, and AppShell renders a loading state until it resolves, so page
// content can't be part of a prerendered static shell and navigations here show
// that loading state briefly. The layout and every page beneath it therefore set
// `instant = false` (pages are validated individually, so each page repeats it).
// This only opts out of instant-navigation validation; prerendering and streaming
// are unaffected. Revisit if auth moves to server-readable cookies.
export const instant = false;

// Signed-in pages are personal; keep them out of search results.
export const metadata: Metadata = {
  robots: { index: false, follow: false },
};

// The shell reads the pathname and auth state, which only exist at request
// time, so it streams in behind a Suspense boundary.
export default function AppLayout({ children }: LayoutProps<"/">) {
  return (
    <Suspense fallback={<LoadingState className="min-h-dvh" />}>
      <AppShell>{children}</AppShell>
    </Suspense>
  );
}
