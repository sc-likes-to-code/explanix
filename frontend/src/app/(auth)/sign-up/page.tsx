import type { Metadata } from "next";
import { Suspense } from "react";

import { AuthForm } from "@/components/layout/auth-form";
import { LoadingState } from "@/components/ui/feedback";

export const metadata: Metadata = { title: "Create account" };

export default function SignUpPage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <AuthForm mode="sign-up" />
    </Suspense>
  );
}
