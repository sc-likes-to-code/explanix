/**
 * Only same-origin relative paths are allowed as post-sign-in redirects.
 * Rejects protocol-relative ("//evil.com") and backslash variants ("/\evil.com"),
 * which browsers normalise to another origin.
 */
export function safeNext(next: string | null | undefined, fallback = "/dashboard"): string {
  if (!next || !next.startsWith("/")) return fallback;
  if (next.startsWith("//") || next.startsWith("/\\")) return fallback;
  if (/[\u0000-\u001f]/.test(next)) return fallback;
  return next;
}
