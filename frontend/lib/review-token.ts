const PREFIX = "prs:review-token:";

/** Stores the one-time review token returned when an analysis is created. */
export function storeReviewToken(analysisId: string, token: string): void {
  try {
    window.localStorage.setItem(`${PREFIX}${analysisId}`, token);
  } catch {
    // Storage unavailable (private mode / quota): the analysis still works read-only.
  }
}

/** The stored review token for this analysis, or null (other browser, storage unavailable). */
export function getReviewToken(analysisId: string): string | null {
  try {
    return window.localStorage.getItem(`${PREFIX}${analysisId}`);
  } catch {
    return null;
  }
}
