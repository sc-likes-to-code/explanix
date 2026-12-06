"use client";

import { RotateCcw } from "lucide-react";
import Link from "next/link";
import { useEffect } from "react";

import { Logo } from "@/components/ui/brand";
import { Button } from "@/components/ui/button";

export default function ErrorPage({ error, retry }: { error: unknown; retry: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <main className="flex min-h-dvh flex-col items-center justify-center gap-8 px-6 py-16 text-center">
      <title>Something went wrong · Explanix</title>
      <Logo />
      <div className="max-w-md space-y-3">
        <p className="text-eyebrow text-coral">Unexpected error</p>
        <h1 className="text-h1">Something went wrong.</h1>
        <p className="text-body-lg text-ink-soft">This page hit a problem it couldn&apos;t recover from. Trying again usually fixes it.</p>
      </div>
      <div className="flex flex-wrap justify-center gap-3">
        <Button onClick={() => retry()}>
          <RotateCcw /> Try again
        </Button>
        <Button variant="ghost" asChild>
          <Link href="/dashboard">Go to dashboard</Link>
        </Button>
      </div>
    </main>
  );
}
