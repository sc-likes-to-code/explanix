import type { Metadata } from "next";

import { Hero } from "@/components/landing/hero";
import {
  CaieSection,
  Differentiation,
  Features,
  FinalCta,
  Footer,
  HowItWorks,
  Introduction,
  Methodology,
} from "@/components/landing/sections";
import { SiteNav } from "@/components/landing/site-nav";

export const metadata: Metadata = {
  alternates: { canonical: "/" },
};

export default function LandingPage() {
  return (
    <>
      <SiteNav />
      <main id="main">
        <Hero />
        <Introduction />
        <HowItWorks />
        <Features />
        <CaieSection />
        <Methodology />
        <Differentiation />
        <FinalCta />
      </main>
      <Footer />
    </>
  );
}
