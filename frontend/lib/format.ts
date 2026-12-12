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

export const VERDICT_RANK: Record<Verdict, number> = {
  LOW_RISK: 0,
  REVIEW_REQUIRED: 1,
  HIGH_RISK: 2,
  BLOCK: 3,
};

export const VERDICTS: Verdict[] = ["LOW_RISK", "REVIEW_REQUIRED", "HIGH_RISK", "BLOCK"];

/** The only description LOW_RISK ever gets: it is never a statement that the change is secure. */
export const LOW_RISK_COPY = "No significant risks detected within the analysis performed";

/** "src/a.ts:3-5", "src/a.ts:3", "src/a.ts" or null. */
export function formatLocation(
  path: string | null,
  start: number | null,
  end?: number | null,
): string | null {
  if (!path) return null;
  if (start === null) return path;
  return end !== null && end !== undefined && end !== start
    ? `${path}:${start}-${end}`
    : `${path}:${start}`;
}

export function formatDateTime(iso: string | null): string {
  if (!iso) return "-";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toISOString().replace("T", " ").slice(0, 16) + " UTC";
}

export function formatDate(iso: string | null): string {
  if (!iso) return "-";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toISOString().slice(0, 10);
}

/** 0-1 factor as a two-decimal string. */
export function formatFactor(value: number | null): string {
  return value === null ? "-" : value.toFixed(2);
}

const SCANNER_LABEL: Record<string, string> = {
  semgrep: "Semgrep",
  gitleaks: "Gitleaks",
  osv_scanner: "OSV-Scanner",
  guarddog: "GuardDog",
  registry_metadata: "Registry metadata",
  sentinel_rules: "Sentinel rules",
  llm: "AI (Gemini)",
};

export function scannerLabel(name: string): string {
  return SCANNER_LABEL[name] ?? humanize(name);
}
