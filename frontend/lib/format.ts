import type { Verdict } from "@/types/api";

export const VERDICT_LABEL: Record<Verdict, string> = {
  BLOCK: "Block",
  HIGH_RISK: "High risk",
  REVIEW_REQUIRED: "Review required",
  LOW_RISK: "Low risk",
};

export function formatDuration(ms: number | null): string {
  if (ms === null) return "-";
  if (ms < 1000) return `${ms} ms`;
  return `${(ms / 1000).toFixed(1)} s`;
}

/** Only https://github.com/ URLs are rendered as links. */
export function isSafeGithubUrl(url: string | null): url is string {
  return url !== null && url.startsWith("https://github.com/");
}

export function humanize(value: string): string {
  return value.replace(/_/g, " ");
}
