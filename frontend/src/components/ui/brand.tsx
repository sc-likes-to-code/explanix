"use client";

import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { cn } from "@/lib/utils";

/**
 * The Explanix mark: open book, microphone with soundwaves, and growing leaf.
 */
export function LogoMark({ className }: { className?: string }) {
  return (
    <Image
      src="/logo.png"
      alt=""
      width={28}
      height={28}
      priority
      className={cn("size-7 rounded-[7px] object-contain", className)}
    />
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
