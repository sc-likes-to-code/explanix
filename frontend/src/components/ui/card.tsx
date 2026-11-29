import * as React from "react";

import { cn } from "@/lib/utils";

/**
 * Card styles:
 *  default  white surface, hairline border, soft shadow
 *  sunken   paper-deep fill, no shadow (secondary groupings)
 *  ruled    notebook ruling (session canvas, hero)
 *  inverse  ink background (one emphatic card per screen at most)
 */
type CardTone = "default" | "sunken" | "ruled" | "inverse";

const tones: Record<CardTone, string> = {
  default: "bg-surface border border-line shadow-sm",
  sunken: "bg-paper-deep/70 border border-transparent",
  ruled: "bg-surface border border-line shadow-sm ruled",
  inverse: "bg-ink text-[#f1ede4] border border-ink shadow-md",
};

export function Card({ className, tone = "default", ...props }: React.ComponentProps<"div"> & { tone?: CardTone }) {
  return <div data-slot="card" className={cn("rounded-2xl", tones[tone], className)} {...props} />;
}

export function CardHeader({ className, ...props }: React.ComponentProps<"div">) {
  return <div className={cn("flex items-start justify-between gap-4 px-6 pt-6", className)} {...props} />;
}

export function CardTitle({ className, ...props }: React.ComponentProps<"h3">) {
  return <h3 className={cn("text-h3 text-ink", className)} {...props} />;
}

export function CardDescription({ className, ...props }: React.ComponentProps<"p">) {
  return <p className={cn("text-body text-ink-soft", className)} {...props} />;
}

export function CardContent({ className, ...props }: React.ComponentProps<"div">) {
  return <div className={cn("px-6 py-5", className)} {...props} />;
}

export function CardFooter({ className, ...props }: React.ComponentProps<"div">) {
  return <div className={cn("flex items-center gap-3 border-t border-line px-6 py-4", className)} {...props} />;
}
