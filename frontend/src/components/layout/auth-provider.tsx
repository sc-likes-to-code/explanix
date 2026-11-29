"use client";

/**
 * Authentication context.
 *
 * Two clearly separated modes:
 *  - "supabase": real Supabase Auth (email + password). The access token is
 *    sent to the backend, which verifies it.
 *  - "development": NEXT_PUBLIC_SUPABASE_* are not set. No real sign-in
 *    happens; the backend must also run with AUTH_MODE=development. The UI
 *    shows a persistent "Development mode" badge so this is never mistaken
 *    for working authentication.
 */

import type { Session } from "@supabase/supabase-js";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

import { isSupabaseConfigured } from "@/lib/env";
import { getSupabase } from "@/lib/supabase";
import { setTokenProvider } from "@/services/api-client";

const DEV_FLAG = "explanix.dev-signed-in";

export interface AuthUser {
  id: string;
  email: string | null;
  displayName: string | null;
}

interface AuthState {
  mode: "supabase" | "development";
  status: "loading" | "signed-in" | "signed-out";
  user: AuthUser | null;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (email: string, password: string, displayName: string) => Promise<{ needsConfirmation: boolean }>;
  signInDevelopment: () => void;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

const DEV_USER: AuthUser = { id: "00000000-0000-4000-8000-000000000001", email: "dev@explanix.local", displayName: "Dev Learner" };

function fromSession(session: Session | null): AuthUser | null {
  if (!session) return null;
  const meta = session.user.user_metadata ?? {};
  return { id: session.user.id, email: session.user.email ?? null, displayName: meta.full_name ?? meta.name ?? null };
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const mode = isSupabaseConfigured ? "supabase" : "development";
  const [status, setStatus] = useState<AuthState["status"]>("loading");
  const [user, setUser] = useState<AuthUser | null>(null);

  useEffect(() => {
    const supabase = getSupabase();
    if (!supabase) {
      setTokenProvider(async () => null);
      // Resolved asynchronously (like the Supabase branch) so the first render always matches the server.
      void Promise.resolve().then(() => {
        const signedIn = window.localStorage.getItem(DEV_FLAG) === "1";
        setUser(signedIn ? DEV_USER : null);
        setStatus(signedIn ? "signed-in" : "signed-out");
      });
      return;
    }
    setTokenProvider(async () => (await supabase.auth.getSession()).data.session?.access_token ?? null);
    supabase.auth.getSession().then(({ data }) => {
      setUser(fromSession(data.session));
      setStatus(data.session ? "signed-in" : "signed-out");
    });
    const { data } = supabase.auth.onAuthStateChange((_event, session) => {
      setUser(fromSession(session));
      setStatus(session ? "signed-in" : "signed-out");
    });
    return () => data.subscription.unsubscribe();
  }, []);

  const signIn = useCallback(async (email: string, password: string) => {
    const supabase = getSupabase();
    if (!supabase) throw new Error("Supabase Auth is not configured. Use development mode.");
    const { error } = await supabase.auth.signInWithPassword({ email, password });
    if (error) throw new Error(error.message);
  }, []);

  const signUp = useCallback(async (email: string, password: string, displayName: string) => {
    const supabase = getSupabase();
    if (!supabase) throw new Error("Supabase Auth is not configured. Use development mode.");
    const { data, error } = await supabase.auth.signUp({ email, password, options: { data: { full_name: displayName } } });
    if (error) throw new Error(error.message);
    return { needsConfirmation: !data.session };
  }, []);

  const signInDevelopment = useCallback(() => {
    if (mode !== "development") return;
    window.localStorage.setItem(DEV_FLAG, "1");
    setUser(DEV_USER);
    setStatus("signed-in");
  }, [mode]);

  const signOut = useCallback(async () => {
    const supabase = getSupabase();
    if (supabase) await supabase.auth.signOut();
    window.localStorage.removeItem(DEV_FLAG);
    setUser(null);
    setStatus("signed-out");
  }, []);

  const value = useMemo<AuthState>(
    () => ({ mode, status, user, signIn, signUp, signInDevelopment, signOut }),
    [mode, status, user, signIn, signUp, signInDevelopment, signOut],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
