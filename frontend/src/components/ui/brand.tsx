"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { cn } from "@/lib/utils";

/**
 * The Explanix mark: an open speech bracket whose inner stroke becomes a
 * rising line — explanation turning into understanding.
 */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden className={cn("size-7", className)}>
      <rect width="32" height="32" rx="9" fill="var(--chalk)" />
      <path d="M11 8.5c-3 2-4.5 4.6-4.5 7.5s1.5 5.5 4.5 7.5" fill="none" stroke="#f6f3ec" strokeWidth="2.4" strokeLinecap="round" />
      <path d="M14 20.5l3.6-3.8 2.8 2.4 4.6-6.6" fill="none" stroke="var(--marker)" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function Logo({ href = "/", className }: { href?: string; className?: string }) {
  const pathname = usePathname();
  return (
    <Link
      href={href}
      scroll
      onClick={(e) => {
        if (pathname === href) {
          e.preventDefault();
          if (window.location.hash) {
            window.history.replaceState(null, "", href);
          }
          window.scrollTo({ top: 0, behavior: "smooth" });
        }
      }}
      className={cn("group inline-flex items-center gap-2.5 rounded-lg", className)}
      aria-label="Explanix home"
    >
      <LogoMark className="transition-transform duration-300 group-hover:-rotate-6" />
      <span className="font-display text-[1.35rem] leading-none tracking-[-0.02em] text-ink [font-variation-settings:'opsz'_48]">
        Explanix
      </span>
    </Link>
  );
}

export function Eyebrow({ children, className }: { children: React.ReactNode; className?: string }) {
  return <p className={cn("text-eyebrow text-chalk", className)}>{children}</p>;
}
