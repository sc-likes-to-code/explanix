"use client";

import { ArrowRight, FlaskConical } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/layout/auth-provider";
import { Button } from "@/components/ui/button";
import { ErrorState, LoadingState } from "@/components/ui/feedback";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { safeNext } from "@/lib/navigation";

export function AuthForm({ mode }: { mode: "sign-in" | "sign-up" }) {
  const auth = useAuth();
  const router = useRouter();
  const params = useSearchParams();
  const next = safeNext(params.get("next"));
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [devBusy, setDevBusy] = useState(false);

  useEffect(() => {
    if (auth.status === "signed-in") router.replace(next);
  }, [auth.status, next, router]);

  if (auth.status === "loading") return <LoadingState label="Checking your session…" />;

  const isSignUp = mode === "sign-up";
  const dev = auth.mode === "development";

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (password.length < 8) return setError("Use at least 8 characters for your password.");
    setBusy(true);
    try {
      if (isSignUp) {
        const { needsConfirmation } = await auth.signUp(email.trim(), password, name.trim());
        if (needsConfirmation) setNotice("Check your inbox to confirm your email, then sign in.");
      } else {
        await auth.signIn(email.trim(), password);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <h1 className="text-h1">{isSignUp ? "Create your account" : "Welcome back"}</h1>
      <p className="mt-2 text-body text-ink-soft">
        {isSignUp ? "Start learning by explaining, in your own words." : "Sign in to continue where you left off."}
      </p>

      {dev && (
        <div className="mt-8 rounded-2xl border border-marker/60 bg-marker-soft/70 p-4">
          <p className="flex items-center gap-2 text-label text-[#7a4f00]">
            <FlaskConical className="size-4" aria-hidden /> Development mode
          </p>
          <p className="mt-1.5 text-body text-ink-soft">
            Supabase Auth isn&apos;t configured (set <code className="font-mono text-[0.8em]">NEXT_PUBLIC_SUPABASE_URL</code> and{" "}
            <code className="font-mono text-[0.8em]">NEXT_PUBLIC_SUPABASE_ANON_KEY</code>). Continue as a local development learner — no real
            authentication takes place.
          </p>
          <Button
            className="mt-4 w-full"
            loading={devBusy}
            onClick={() => {
              if (devBusy) return;
              setDevBusy(true);
              auth.signInDevelopment();
              router.replace(next);
            }}
          >
            Continue in development mode <ArrowRight />
          </Button>
        </div>
      )}

      <form onSubmit={onSubmit} className="mt-8 space-y-4">
        <fieldset disabled={dev || busy} className="space-y-4 disabled:opacity-60">
          {isSignUp && (
            <div className="space-y-1.5">
              <Label htmlFor="name">Name</Label>
              <Input id="name" autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} required maxLength={120} />
            </div>
          )}
          <div className="space-y-1.5">
            <Label htmlFor="email">Email</Label>
            <Input id="email" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="password">Password</Label>
            <Input id="password" type="password" autoComplete={isSignUp ? "new-password" : "current-password"} value={password} onChange={(e) => setPassword(e.target.value)} required minLength={8} />
          </div>
          {error && <ErrorState title={isSignUp ? "Couldn't create account" : "Couldn't sign in"} message={error} />}
          {notice && <p className="rounded-xl bg-chalk-soft p-3 text-body text-chalk-deep">{notice}</p>}
          <Button type="submit" size="lg" className="w-full" loading={busy}>
            {isSignUp ? "Create account" : "Sign in"}
          </Button>
        </fieldset>
      </form>

      <p className="mt-6 text-center text-body text-ink-soft">
        {isSignUp ? "Already have an account? " : "New to Explanix? "}
        <Link className="font-semibold text-chalk underline-offset-4 hover:underline" href={`${isSignUp ? "/sign-in" : "/sign-up"}?next=${encodeURIComponent(next)}`}>
          {isSignUp ? "Sign in" : "Create an account"}
        </Link>
      </p>
    </div>
  );
}
