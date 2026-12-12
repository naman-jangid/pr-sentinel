import { ApiError } from "@/services/api";

/** Plain-text user-facing message for an API/transport error. */
export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    const parts = [err.title ?? err.message];
    if (err.detail) parts.push(err.detail);
    if (err.retryAfter !== null) parts.push(`Retry in ${err.retryAfter}s.`);
    return parts.join(" - ");
  }
  return "Something went wrong. Please try again.";
}
