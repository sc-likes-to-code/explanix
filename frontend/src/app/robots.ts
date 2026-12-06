import type { MetadataRoute } from "next";

import { env } from "@/lib/env";

/** Public marketing and auth pages may be crawled; the signed-in app may not. */
export default function robots(): MetadataRoute.Robots {
  return {
    rules: {
      userAgent: "*",
      allow: "/",
      disallow: ["/dashboard", "/learn", "/session/", "/reports", "/settings"],
    },
    sitemap: `${env.siteUrl}/sitemap.xml`,
  };
}
