/**
 * Public (browser-safe) configuration. Only NEXT_PUBLIC_* values belong here.
 * The Supabase service-role key and the Gemini key are backend-only and must
 * never be referenced from the frontend.
 */

/**
 * Public origin of this site. Prefers NEXT_PUBLIC_SITE_URL, then the Vercel
 * production domain, and only falls back to localhost outside production.
 */
function resolveSiteUrl(): string {
  const explicit = process.env.NEXT_PUBLIC_SITE_URL;
  if (explicit) return explicit.replace(/\/$/, "");
  const vercelHost =
    process.env.VERCEL_PROJECT_PRODUCTION_URL || process.env.NEXT_PUBLIC_VERCEL_PROJECT_PRODUCTION_URL;
  if (vercelHost) return `https://${vercelHost.replace(/^https?:\/\//, "").replace(/\/$/, "")}`;
  return "http://localhost:3000";
}

export const env = {
  apiUrl: (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, ""),
  /** Public origin of this site, for absolute links in metadata, robots and the sitemap. */
  siteUrl: resolveSiteUrl(),
  supabaseUrl: process.env.NEXT_PUBLIC_SUPABASE_URL || "",
  supabaseAnonKey: process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY || "",
} as const;

/** True when Supabase Auth can be used. Otherwise the app runs in development auth mode. */
export const isSupabaseConfigured = Boolean(env.supabaseUrl && env.supabaseAnonKey);

export function wsUrl(path: string): string {
  const base = env.apiUrl.replace(/^http/, "ws");
  return `${base}${path}`;
}
