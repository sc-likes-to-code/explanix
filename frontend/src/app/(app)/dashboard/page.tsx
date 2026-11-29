import type { Metadata } from "next";

import { DashboardView } from "@/components/dashboard/dashboard-view";

export const metadata: Metadata = { title: "Dashboard" };
// Signed-in content resolves in the browser; see app/(app)/layout.tsx.
export const instant = false;

export default function DashboardPage() {
  return <DashboardView />;
}
