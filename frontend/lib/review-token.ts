const PREFIX = "prs:review-token:";

/** Stores the one-time review token returned when an analysis is created. */
export function storeReviewToken(analysisId: string, token: string): void {
  try {
    window.localStorage.setItem(`${PREFIX}${analysisId}`, token);
  } catch {
    // Storage unavailable (private mode / quota): the analysis still works read-only.
  }
}
