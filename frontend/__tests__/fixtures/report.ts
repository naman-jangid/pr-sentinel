// Test-only mock data. Not real analysis output, except the JSON under sample-reports/,
// which was captured from the running stack on synthetic fixture scenarios (secrets redacted).
import cleanRefactor from "./sample-reports/clean-refactor.json";
import leakedSecret from "./sample-reports/leaked-secret.json";
import silentBreaker from "./sample-reports/silent-breaker.json";
import trojanHorse from "./sample-reports/trojan-horse.json";
import type { Finding, ReportView, StepView } from "@/types/api";

/** Real report JSON for the four demo scenarios (deep-copied per call). */
export const SAMPLE_REPORTS = {
  "trojan-horse": trojanHorse,
  "silent-breaker": silentBreaker,
  "clean-refactor": cleanRefactor,
  "leaked-secret": leakedSecret,
} as const;

export function sampleReport(key: keyof typeof SAMPLE_REPORTS): ReportView {
  return structuredClone(SAMPLE_REPORTS[key]) as unknown as ReportView;
}

export function makeFinding(over: Partial<Finding> = {}): Finding {
  return {
    id: "00000000-0000-0000-0000-000000000001",
    display_id: "F1",
    fingerprint: "fp1",
    provenance: "scanner",
    sources: ["semgrep"],
    rule_id: "test.rule",
    category: "sast",
    severity: "high",
    confidence: "high",
    title: "Test finding",
    description: "A description",
    file_path: "src/app.ts",
    line_start: 12,
    line_end: 12,
    package_name: null,
    package_ecosystem: null,
    package_version: null,
    vulnerability_id: null,
    vulnerability_aliases: [],
    introduced: "introduced",
    evidence: [
      {
        kind: "code",
        source: "semgrep",
        file_path: "src/app.ts",
        line_start: 12,
        line_end: 12,
        snippet: "const x = '<script>alert(1)</script>';",
        package: null,
        related_finding_id: null,
        detail: "Matched here",
      },
    ],
    remediation: null,
    risk_group_ids: [],
    review_status: "unreviewed",
    ai_validation: null,
    signal_weight: null,
    reach: null,
    ...over,
  };
}

export function makeReport(verdict: ReportView["verdict"]["final"] = "LOW_RISK"): ReportView {
  return {
    analysis: {
      id: "a1",
      status: "completed",
      completeness: "full",
      error: null,
      pr: {
        source_type: "github",
        url: "https://github.com/o/r/pull/1",
        owner: "o",
        repo: "r",
        number: 1,
        scenario_key: null,
        title: "t",
        author: null,
        base_ref: null,
        head_ref: null,
        head_sha: "abcdef123456",
      },
      steps: [],
      final_verdict: verdict,
      risk_score: 0,
      is_demo: false,
      created_at: "2026-01-01T00:00:00Z",
      started_at: null,
      completed_at: null,
    },
    verdict: { final: verdict, deterministic: verdict, ai_adjusted: null, human_override: null },
    assessment: {
      score: 0,
      display_score: 0,
      band: verdict,
      dimensions: [],
      triggers: [],
      coverage: { level: "medium", analysed: [], not_analysed: [], notes: [] },
      packages: [],
      deterministic_verdict: verdict,
      ai_adjusted_verdict: null,
      final_verdict: verdict,
    },
    summary: { deterministic: "summary", ai: null, recommended_actions: [] },
    findings: [],
    scanner_runs: [],
    changed_files: [],
    limitations: [],
    ai: { status: "skipped", skip_reason: "not_implemented", error: null, result: null },
    dependency_changes: [],
    blast_radius: null,
    risk_groups: [],
    reviews: [],
    human_override: null,
    simulated: [],
    policy_hash: null,
    engine_version: "test",
  };
}

export const steps: StepView[] = [
  {
    node: "fetch",
    label: "Fetch PR",
    status: "succeeded",
    started_at: null,
    finished_at: null,
    duration_ms: 1500,
    message: null,
  },
  {
    node: "blast",
    label: "Blast radius",
    status: "skipped",
    started_at: null,
    finished_at: null,
    duration_ms: null,
    message: "Not implemented yet",
  },
];
