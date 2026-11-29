import type { Metadata } from "next";

import { SettingsView } from "@/components/settings/settings-view";

export const metadata: Metadata = { title: "Settings" };
// Signed-in content resolves in the browser; see app/(app)/layout.tsx.
export const instant = false;

export default function SettingsPage() {
  return <SettingsView />;
}
