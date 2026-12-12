"use client";

import { useSyncExternalStore } from "react";
import { getReviewToken } from "@/lib/review-token";

function subscribe(onChange: () => void): () => void {
  window.addEventListener("storage", onChange);
  return () => window.removeEventListener("storage", onChange);
}

/**
 * The review token for an analysis, read from localStorage in the browser only.
 * The server snapshot is null, so the server render never claims review rights.
 */
export function useReviewToken(analysisId: string): string | null {
  return useSyncExternalStore(
    subscribe,
    () => getReviewToken(analysisId),
    () => null,
  );
}
