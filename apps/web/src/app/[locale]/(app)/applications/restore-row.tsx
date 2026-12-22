"use client";

import { useEffect } from "react";

/** The browser can resolve the fragment before the streamed list has mounted. */
export function RestoreRow() {
  useEffect(() => {
    const id = window.location.hash.slice(1);
    if (!id.startsWith("application-")) return;
    const row = document.getElementById(id);
    if (!row) return;
    const frame = requestAnimationFrame(() => {
      row.focus({ preventScroll: true });
      row.scrollIntoView({ block: "center", behavior: "instant" });
    });
    return () => cancelAnimationFrame(frame);
  }, []);
  return null;
}
