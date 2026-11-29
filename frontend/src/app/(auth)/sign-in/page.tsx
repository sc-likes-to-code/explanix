import type { Metadata } from "next";
import { Suspense } from "react";

import { AuthForm } from "@/components/layout/auth-form";
import { LoadingState } from "@/components/ui/feedback";

export const metadata: Metadata = { title: "Sign in" };

export default function SignInPage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <AuthForm mode="sign-in" />
    </Suspense>
  );
}
