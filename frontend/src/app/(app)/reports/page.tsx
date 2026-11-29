import type { Metadata } from "next";

import { ReportsList } from "@/components/reports/reports-list";

export const metadata: Metadata = { title: "Reports" };
// Signed-in content resolves in the browser; see app/(app)/layout.tsx.
export const instant = false;

export default function ReportsPage() {
  return <ReportsList />;
}
