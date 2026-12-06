/**
 * Public (browser-safe) configuration. Only NEXT_PUBLIC_* values belong here.
 * The Supabase service-role key and the Gemini key are backend-only and must
 * never be referenced from the frontend.
 */

export const env = {
  apiUrl: (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, ""),
  /** Public origin of this site, for absolute links in metadata, robots and the sitemap. */
  siteUrl: (process.env.NEXT_PUBLIC_SITE_URL || "http://localhost:3000").replace(/\/$/, ""),
  supabaseUrl: process.env.NEXT_PUBLIC_SUPABASE_URL || "",
  supabaseAnonKey: process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY || "",
} as const;

/** True when Supabase Auth can be used. Otherwise the app runs in development auth mode. */
export const isSupabaseConfigured = Boolean(env.supabaseUrl && env.supabaseAnonKey);

export function wsUrl(path: string): string {
  const base = env.apiUrl.replace(/^http/, "ws");
  return `${base}${path}`;
}
