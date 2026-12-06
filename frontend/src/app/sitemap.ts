import type { MetadataRoute } from "next";

import { env } from "@/lib/env";

/** Only the public pages; everything else needs a signed-in learner. */
export default function sitemap(): MetadataRoute.Sitemap {
  return [
    { url: `${env.siteUrl}/`, changeFrequency: "monthly", priority: 1 },
    { url: `${env.siteUrl}/sign-in`, changeFrequency: "yearly", priority: 0.3 },
    { url: `${env.siteUrl}/sign-up`, changeFrequency: "yearly", priority: 0.5 },
  ];
}
