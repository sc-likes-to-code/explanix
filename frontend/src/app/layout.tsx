import type { Metadata, Viewport } from "next";
import { Fraunces, Instrument_Sans, JetBrains_Mono } from "next/font/google";

import { Providers } from "@/components/layout/providers";
import { env } from "@/lib/env";

import "./globals.css";

const fraunces = Fraunces({
  variable: "--font-fraunces",
  subsets: ["latin"],
  axes: ["opsz", "SOFT"],
  display: "swap",
});

const instrument = Instrument_Sans({
  variable: "--font-instrument",
  subsets: ["latin"],
  display: "swap",
});

const jetbrains = JetBrains_Mono({
  variable: "--font-jetbrains",
  subsets: ["latin"],
  display: "swap",
});

const DESCRIPTION =
  "A voice-first learning companion. Explain concepts in your own words; Explanix listens, finds the gaps, and only helps when you ask.";

export const metadata: Metadata = {
  metadataBase: new URL(env.siteUrl),
  title: { default: "Explanix — Learn by Teaching", template: "%s · Explanix" },
  description: DESCRIPTION,
  applicationName: "Explanix",
  openGraph: {
    type: "website",
    siteName: "Explanix",
    title: "Explanix — Learn by Teaching",
    description: DESCRIPTION,
    url: "/",
    locale: "en_US",
  },
  twitter: {
    card: "summary_large_image",
    title: "Explanix — Learn by Teaching",
    description: DESCRIPTION,
  },
};

export const viewport: Viewport = {
  themeColor: "#f6f3ec",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${fraunces.variable} ${instrument.variable} ${jetbrains.variable} h-full`}>
      <body className="min-h-full">
        {/* Scroll reveals start hidden and need JS to appear; without it, show them. */}
        <noscript>
          <style>{"[data-reveal]{opacity:1!important;transform:none!important}"}</style>
        </noscript>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
