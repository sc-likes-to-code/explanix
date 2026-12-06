"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

/**
 * Warns before the learner leaves a page with unsaved changes.
 *
 * - Closing the tab, reloading or typing a new URL: the browser's own
 *   "Leave site?" prompt (beforeunload).
 * - Clicking an in-app link: the click is held and `pendingHref` is set, so the
 *   page can show its own confirmation; call `leave()` to go or `stay()` to cancel.
 *
 * The browser back button is not intercepted: the App Router has no supported
 * way to cancel a history navigation.
 */
export function useLeaveGuard(active: boolean) {
  const router = useRouter();
  const [pendingHref, setPendingHref] = useState<string | null>(null);

  useEffect(() => {
    if (!active) return;
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    const onClick = (e: MouseEvent) => {
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      const anchor = (e.target as Element | null)?.closest?.("a[href]");
      if (!(anchor instanceof HTMLAnchorElement)) return;
      if (anchor.target && anchor.target !== "_self") return;
      if (anchor.hasAttribute("download")) return;
      const url = new URL(anchor.href, window.location.href);
      if (url.origin === window.location.origin && url.pathname === window.location.pathname) return;
      e.preventDefault();
      e.stopPropagation();
      setPendingHref(url.origin === window.location.origin ? url.pathname + url.search + url.hash : url.href);
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    // Capture phase, so the click is held before next/link handles it.
    document.addEventListener("click", onClick, true);
    return () => {
      window.removeEventListener("beforeunload", onBeforeUnload);
      document.removeEventListener("click", onClick, true);
    };
  }, [active]);

  const stay = useCallback(() => setPendingHref(null), []);
  const leave = useCallback(() => {
    const href = pendingHref;
    setPendingHref(null);
    if (!href) return;
    if (href.startsWith("/")) router.push(href);
    else window.location.assign(href);
  }, [pendingHref, router]);

  return { pendingHref, stay, leave };
}
