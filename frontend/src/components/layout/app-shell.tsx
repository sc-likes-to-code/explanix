"use client";

import { BarChart3, FlaskConical, Home, LogOut, Mic, Settings } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";

import { useAuth } from "@/components/layout/auth-provider";
import { Button } from "@/components/ui/button";
import { Logo } from "@/components/ui/brand";
import { LoadingState } from "@/components/ui/feedback";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

const NAV = [
  { href: "/dashboard", label: "Dashboard", icon: Home },
  { href: "/learn", label: "Learn", icon: Mic },
  { href: "/reports", label: "Reports", icon: BarChart3 },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function DevModeBadge({ className }: { className?: string }) {
  const { mode } = useAuth();
  if (mode !== "development") return null;
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span tabIndex={0} className={cn("inline-flex items-center gap-1.5 rounded-full bg-marker-soft px-2.5 py-1 text-caption font-semibold text-[#7a4f00]", className)}>
          <FlaskConical className="size-3.5" aria-hidden /> Dev mode
        </span>
      </TooltipTrigger>
      <TooltipContent>Supabase Auth isn&apos;t configured — you&apos;re signed in as a local development learner.</TooltipContent>
    </Tooltip>
  );
}

/** Client-side route protection for the authenticated area. */
function useRequireAuth() {
  const { status } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  useEffect(() => {
    if (status === "signed-out") router.replace(`/sign-in?next=${encodeURIComponent(pathname)}`);
  }, [status, router, pathname]);
  return status;
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const status = useRequireAuth();
  const pathname = usePathname();
  const { user, signOut } = useAuth();
  const focusMode = pathname.startsWith("/session/");

  if (status !== "signed-in") {
    return <LoadingState className="min-h-dvh" label={status === "loading" ? "Checking your session…" : "Redirecting to sign in…"} />;
  }

  if (focusMode) return <div className="min-h-dvh">{children}</div>;

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[248px_1fr]">
      <aside className="sticky top-0 hidden h-dvh flex-col border-r border-line bg-paper px-4 py-6 lg:flex">
        <div className="px-2">
          <Logo href="/dashboard" />
        </div>
        <nav aria-label="App" className="mt-10 flex flex-col gap-1">
          {NAV.map(({ href, label, icon: Icon }) => {
            const active = pathname === href || pathname.startsWith(`${href}/`);
            return (
              <Link
                key={href}
                href={href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "flex items-center gap-3 rounded-xl px-3 py-2.5 text-label transition-colors",
                  active ? "bg-surface text-ink shadow-sm ring-1 ring-line" : "text-ink-soft hover:bg-paper-deep hover:text-ink",
                )}
              >
                <Icon className={cn("size-[18px]", active && "text-chalk")} aria-hidden /> {label}
              </Link>
            );
          })}
        </nav>
        <div className="mt-auto space-y-3 border-t border-line px-2 pt-5">
          <DevModeBadge />
          <div className="flex items-center gap-3">
            <span className="grid size-9 place-items-center rounded-full bg-chalk-soft font-display text-chalk">
              {(user?.displayName ?? user?.email ?? "?").slice(0, 1).toUpperCase()}
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-label">{user?.displayName ?? "Learner"}</p>
              <p className="truncate text-caption text-ink-faint">{user?.email}</p>
            </div>
            <Button variant="ghost" size="icon-sm" onClick={() => void signOut()} aria-label="Sign out">
              <LogOut />
            </Button>
          </div>
        </div>
      </aside>

      <div className="flex min-h-dvh flex-col pb-20 lg:pb-0">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-line bg-paper/90 px-5 backdrop-blur-md lg:hidden">
          <Logo href="/dashboard" />
          <div className="flex items-center gap-2">
            <DevModeBadge />
            <Button variant="ghost" size="icon-sm" onClick={() => void signOut()} aria-label="Sign out">
              <LogOut />
            </Button>
          </div>
        </header>
        <main id="main" className="flex-1">
          {children}
        </main>
      </div>

      {/* Mobile tab bar */}
      <nav aria-label="App" className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-4 border-t border-line bg-paper/95 pb-[env(safe-area-inset-bottom)] backdrop-blur-md lg:hidden">
        {NAV.map(({ href, label, icon: Icon }) => {
          const active = pathname === href || pathname.startsWith(`${href}/`);
          return (
            <Link key={href} href={href} aria-current={active ? "page" : undefined} className={cn("flex flex-col items-center gap-1 py-2.5 text-caption", active ? "text-chalk" : "text-ink-soft")}>
              <Icon className="size-5" aria-hidden />
              {label}
            </Link>
          );
        })}
      </nav>
    </div>
  );
}

export function PageContainer({ children, className }: { children: React.ReactNode; className?: string }) {
  return <div className={cn("mx-auto w-full max-w-6xl px-5 py-8 sm:px-8 lg:py-12", className)}>{children}</div>;
}

export function PageHeader({ eyebrow, title, description, actions }: { eyebrow?: string; title: React.ReactNode; description?: string; actions?: React.ReactNode }) {
  return (
    <div className="mb-10 flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
      <div>
        {eyebrow && <p className="text-eyebrow text-chalk">{eyebrow}</p>}
        <h1 className="mt-2 text-h1">{title}</h1>
        {description && <p className="mt-2 max-w-2xl text-body-lg text-ink-soft">{description}</p>}
      </div>
      {actions && <div className="flex shrink-0 gap-2">{actions}</div>}
    </div>
  );
}
