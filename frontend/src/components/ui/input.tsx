import * as React from "react";

import { cn } from "@/lib/utils";

/**
 * Input variants:
 *  default  surface field with hairline border
 *  quiet    paper-deep fill, used inside cards (e.g. typed explanation)
 */
function Input({ className, type, variant = "default", ...props }: React.ComponentProps<"input"> & { variant?: "default" | "quiet" }) {
  return (
    <input
      type={type}
      data-slot="input"
      className={cn(
        "h-11 w-full min-w-0 rounded-xl px-3.5 text-[0.9375rem] text-ink transition-[border-color,box-shadow] outline-none",
        "placeholder:text-ink-faint disabled:cursor-not-allowed disabled:opacity-60",
        "focus-visible:border-chalk focus-visible:ring-4 focus-visible:ring-chalk/15",
        "aria-invalid:border-coral aria-invalid:ring-4 aria-invalid:ring-coral/15",
        variant === "default" ? "border border-line-strong bg-surface" : "border border-transparent bg-paper-deep",
        className,
      )}
      {...props}
    />
  );
}

export { Input };
