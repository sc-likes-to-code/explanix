"use client";

import { useSyncExternalStore } from "react";

/**
 * Subscribe to a CSS media query. On the server (and before hydration) it
 * returns `serverValue`, so pick the value that matches the server-rendered
 * markup. Only use it for presentation details that CSS classes can't express
 * (e.g. a numeric size passed to an SVG component).
 */
export function useMediaQuery(query: string, serverValue = false): boolean {
  return useSyncExternalStore(
    (onChange) => {
      const mql = window.matchMedia(query);
      mql.addEventListener("change", onChange);
      return () => mql.removeEventListener("change", onChange);
    },
    () => window.matchMedia(query).matches,
    () => serverValue,
  );
}
