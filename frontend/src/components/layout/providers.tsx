"use client";

import { MotionConfig } from "motion/react";

import { AuthProvider } from "@/components/layout/auth-provider";
import { Toaster } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";

export function Providers({ children }: { children: React.ReactNode }) {
  return (
    // reducedMotion="user" honours the OS "reduce motion" setting for every animation.
    <MotionConfig reducedMotion="user">
      <AuthProvider>
        <TooltipProvider delayDuration={250}>
          {children}
          <Toaster position="bottom-right" />
        </TooltipProvider>
      </AuthProvider>
    </MotionConfig>
  );
}
