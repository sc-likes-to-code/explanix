import type { Metadata } from "next";
import Link from "next/link";

import { Logo } from "@/components/ui/brand";
import { Button } from "@/components/ui/button";

export const metadata: Metadata = {
  title: "Page not found",
};

export default function NotFound() {
  return (
    <main className="flex min-h-dvh flex-col items-center justify-center gap-8 px-6 py-16 text-center">
      <Logo />
      <div className="max-w-md space-y-3">
        <p className="text-eyebrow text-chalk">404</p>
        <h1 className="text-h1">
          This page isn&apos;t <span className="marker italic">here</span>.
        </h1>
        <p className="text-body-lg text-ink-soft">The link may be old or mistyped. Your sessions and reports are safe on your dashboard.</p>
      </div>
      <div className="flex flex-wrap justify-center gap-3">
        <Button asChild>
          <Link href="/dashboard">Go to dashboard</Link>
        </Button>
        <Button variant="ghost" asChild>
          <Link href="/">Home</Link>
        </Button>
      </div>
    </main>
  );
}
