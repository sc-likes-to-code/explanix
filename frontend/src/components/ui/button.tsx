import { cva, type VariantProps } from "class-variance-authority";
import { Loader2 } from "lucide-react";
import { Slot } from "radix-ui";
import * as React from "react";

import { cn } from "@/lib/utils";

/**
 * Explanix button. Variants:
 *  primary    chalk-green, the main action on a screen (one per view)
 *  secondary  paper-deep fill, supporting actions
 *  outline    hairline border, tertiary actions
 *  ghost      no chrome, for toolbars and nav
 *  highlight  marker amber, reserved for "yes, help me"-type learner choices
 *  danger     destructive actions (end session)
 *  link       inline text action
 */
const buttonVariants = cva(
  [
    "inline-flex shrink-0 items-center justify-center gap-2 rounded-full font-semibold whitespace-nowrap select-none",
    "transition-[background-color,color,box-shadow,transform] duration-[var(--duration-fast)] ease-[var(--ease-out)]",
    "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-chalk",
    "active:translate-y-px disabled:pointer-events-none disabled:opacity-50",
    "[&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4",
  ].join(" "),
  {
    variants: {
      variant: {
        primary: "bg-chalk text-primary-foreground shadow-sm hover:bg-chalk-deep",
        secondary: "bg-paper-deep text-ink hover:bg-line",
        outline: "border border-line-strong bg-surface text-ink hover:border-ink-faint hover:bg-paper",
        ghost: "text-ink-soft hover:bg-paper-deep hover:text-ink",
        highlight: "bg-marker text-ink shadow-sm hover:bg-[#e8a92c]",
        danger: "bg-coral-soft text-coral hover:bg-coral hover:text-white",
        link: "rounded-none px-0 text-chalk underline-offset-4 hover:underline",
      },
      size: {
        sm: "h-8 px-3.5 text-[0.8125rem]",
        md: "h-10 px-5 text-sm",
        lg: "h-12 px-6 text-[0.9375rem]",
        xl: "h-14 px-8 text-base",
        icon: "size-10",
        "icon-sm": "size-8",
        "icon-lg": "size-12",
      },
    },
    defaultVariants: { variant: "primary", size: "md" },
  },
);

interface ButtonProps extends React.ComponentProps<"button">, VariantProps<typeof buttonVariants> {
  asChild?: boolean;
  loading?: boolean;
}

function Button({ className, variant, size, asChild = false, loading = false, children, disabled, ...props }: ButtonProps) {
  const Comp = asChild ? Slot.Root : "button";
  return (
    <Comp
      data-slot="button"
      className={cn(buttonVariants({ variant, size }), className)}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...props}
    >
      {asChild ? (
        children
      ) : (
        <>
          {loading && <Loader2 className="animate-spin" aria-hidden />}
          {children}
        </>
      )}
    </Comp>
  );
}

export { Button, buttonVariants };
