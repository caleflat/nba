"use client";

import { useEffect, useRef } from "react";
import { usePathname } from "next/navigation";

const IGNORE_KEY = "fiveonfive-ignore-visits";
const SESSION_KEY = "fiveonfive-visit-sid";

function getOrCreateSessionId(): string {
  try {
    let sid = window.sessionStorage.getItem(SESSION_KEY);
    if (!sid) {
      sid =
        typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
          ? crypto.randomUUID().slice(0, 12)
          : Math.random().toString(36).slice(2, 14);
      window.sessionStorage.setItem(SESSION_KEY, sid);
    }
    return sid;
  } catch {
    return "anon";
  }
}

export function VisitTracker() {
  const pathname = usePathname();
  const lastTrackedRef = useRef<string | null>(null);
  const initialReferrerRef = useRef<string | null>(null);

  useEffect(() => {
    if (typeof window === "undefined") return;

    // Allow owner to permanently opt out/in via ?notrack=1 or ?notrack=0
    try {
      const sp = new URLSearchParams(window.location.search);
      const nt = sp.get("notrack");
      if (nt === "1") {
        window.localStorage.setItem(IGNORE_KEY, "1");
        return;
      }
      if (nt === "0") {
        window.localStorage.removeItem(IGNORE_KEY);
      }
      if (window.localStorage.getItem(IGNORE_KEY) === "1") {
        return;
      }
    } catch {
      // Ignore storage restrictions
    }

    // Never pollute production analytics from local development
    const host = window.location.hostname;
    if (host === "localhost" || host === "127.0.0.1") {
      return;
    }

    if (!pathname || lastTrackedRef.current === pathname) return;
    lastTrackedRef.current = pathname;

    if (initialReferrerRef.current === null) {
      initialReferrerRef.current = document.referrer || "";
    }

    const payload = JSON.stringify({
      session_id: getOrCreateSessionId(),
      path: pathname,
      referrer: initialReferrerRef.current,
    });
    const endpoint = "/api/visit";

    try {
      if (typeof navigator.sendBeacon === "function") {
        const blob = new Blob([payload], { type: "application/json" });
        if (navigator.sendBeacon(endpoint, blob)) return;
      }
      void fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: payload,
        keepalive: true,
      }).catch(() => {});
    } catch {
      // Never impact UX on telemetry failure
    }
  }, [pathname]);

  return null;
}
