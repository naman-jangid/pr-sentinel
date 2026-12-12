export type CheckStatus = "ok" | "error" | "missing" | "pending";

export type ScannerName = "semgrep" | "gitleaks" | "osv_scanner" | "guarddog";

export interface ReadinessResponse {
  status: "ok" | "degraded" | "unavailable";
  version: string;
  checks: {
    database: { status: "ok" | "error"; detail: string | null };
    migrations: {
      status: "ok" | "pending" | "error";
      current: string | null;
      head: string | null;
    };
    scanners: Record<
      ScannerName,
      { status: "ok" | "missing" | "error"; version: string | null }
    >;
  };
}

// ---------------------------------------------------------------------------
// Analysis API contract. Mirrors backend/app/schemas/{api,assessment,findings,enums,pr}.py.
// Datetimes are ISO strings, UUIDs are strings, enums are their string values.
// ---------------------------------------------------------------------------

export type Verdict = "LOW_RISK" | "REVIEW_REQUIRED" | "HIGH_RISK" | "BLOCK";
export type Severity = "critical" | "high" | "medium" | "low" | "info";
export type Confidence = "high" | "medium" | "low";
export type Provenance = "scanner" | "heuristic" | "ai_hypothesis";
export type ReviewStatus =
  | "unreviewed"
  | "confirmed"
  | "false_positive"
  | "accepted_risk"
  | "needs_investigation";
export type Introduced = "introduced" | "pre_existing" | "unknown";
export type Category =
  | "sast"
  | "dependency_vulnerability"
  | "supply_chain_signal"
  | "secret"
  | "ci_cd"
  | "configuration"
  | "interface_change"
  | "test_gap"
  | "sensitive_change"
  | "api_contract"
  | "scanner_tampering"
  | "intent_mismatch";
export type FindingSource =
  | "semgrep"
  | "gitleaks"
  | "osv_scanner"
  | "guarddog"
  | "registry_metadata"
  | "sentinel_rules"
  | "llm";
export type ScannerStatus = "succeeded" | "failed" | "timed_out" | "skipped";
export type AnalysisStatus = "queued" | "running" | "completed" | "failed";
export type Completeness = "full" | "partial";
export type SourceType = "github" | "fixture";
export type StepStatus = "pending" | "running" | "succeeded" | "failed" | "skipped";
export type AIMode = "auto" | "always" | "never";
export type AIStatus = "not_requested" | "skipped" | "succeeded" | "failed";

export interface AnalysisOptions {
  ai_mode: AIMode;
}
export interface CreateAnalysisRequest {
  pr_url: string;
  options: AnalysisOptions;
}
export interface CreateDemoAnalysisRequest {
  options: AnalysisOptions;
}
export interface AnalysisLinks {
  self: string;
  report: string;
}
export interface CreateAnalysisResponse {
  analysis_id: string;
  status: AnalysisStatus;
  review_token: string;
  links: AnalysisLinks;
}

export interface StepView {
  node: string;
  label: string;
  status: StepStatus;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number | null;
  message: string | null;
}

export interface PRView {
  source_type: SourceType;
  url: string | null;
  owner: string | null;
  repo: string | null;
  number: number | null;
  scenario_key: string | null;
  title: string | null;
  author: string | null;
  base_ref: string | null;
  head_ref: string | null;
  head_sha: string | null;
}

export interface AnalysisErrorView {
  code: string;
  message: string;
}

export interface AnalysisView {
  id: string;
  status: AnalysisStatus;
  completeness: Completeness | null;
  error: AnalysisErrorView | null;
  pr: PRView;
  steps: StepView[];
  final_verdict: Verdict | null;
  risk_score: number | null;
  is_demo: boolean;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface VerdictView {
  final: Verdict;
  deterministic: Verdict;
  ai_adjusted: Verdict | null;
  human_override: Verdict | null;
}

export interface AIView {
  status: AIStatus;
  skip_reason: string | null;
}

export type DimensionKey =
  | "vulnerability_severity"
  | "exploitability"
  | "dependency_reputation"
  | "code_change"
  | "secret_exposure"
  | "cicd_config";

export interface DimensionScore {
  key: DimensionKey;
  label: string;
  weight: number;
  score: number;
  contribution: number;
  driver_finding_ids: string[];
  computed: boolean;
}

export interface RuleTrigger {
  rule_id: string;
  kind: "gate" | "floor" | "coverage" | "ai_escalation";
  verdict: Verdict;
  explanation: string;
  finding_ids: string[];
}

export interface Coverage {
  level: "high" | "medium" | "low";
  analysed: string[];
  not_analysed: string[];
  notes: string[];
}

export interface RiskAssessment {
  score: number;
  display_score: number;
  band: Verdict;
  dimensions: DimensionScore[];
  triggers: RuleTrigger[];
  coverage: Coverage;
  deterministic_verdict: Verdict;
  ai_adjusted_verdict: Verdict | null;
  final_verdict: Verdict;
}

export interface RecommendedAction {
  text: string;
  finding_ids: string[];
}

export interface ReportSummary {
  deterministic: string;
  ai: string | null;
  recommended_actions: RecommendedAction[];
}

export type EvidenceKind =
  | "code"
  | "scanner_output"
  | "dependency_metadata"
  | "graph_path"
  | "pr_metadata";

export interface EvidenceRef {
  kind: EvidenceKind;
  source: FindingSource;
  file_path: string | null;
  line_start: number | null;
  line_end: number | null;
  snippet: string | null;
  package: string | null;
  related_finding_id: string | null;
  detail: string;
}

export interface Finding {
  id: string;
  display_id: string;
  fingerprint: string;
  provenance: Provenance;
  sources: FindingSource[];
  rule_id: string | null;
  category: Category;
  severity: Severity;
  confidence: Confidence;
  title: string;
  description: string;
  file_path: string | null;
  line_start: number | null;
  line_end: number | null;
  package_name: string | null;
  package_ecosystem: "npm" | "pypi" | null;
  package_version: string | null;
  vulnerability_id: string | null;
  vulnerability_aliases: string[];
  introduced: Introduced;
  evidence: EvidenceRef[];
  remediation: string | null;
  risk_group_ids: string[];
  review_status: ReviewStatus;
  ai_validation: "validated" | "rejected" | null;
}

export interface ScannerRun {
  scanner: FindingSource;
  status: ScannerStatus;
  tool_version: string | null;
  started_at: string | null;
  duration_ms: number | null;
  exit_code: number | null;
  findings_count: number;
  targets_count: number | null;
  applicable: boolean;
  reason: string | null;
}

export interface ChangedFile {
  path: string;
  previous_path: string | null;
  status: string;
  additions: number;
  deletions: number;
  is_binary: boolean;
  language: string | null;
  is_test: boolean;
  is_generated: boolean;
  is_manifest: boolean;
  is_lockfile: boolean;
  sensitive_categories: string[];
}

export interface ReportView {
  analysis: AnalysisView;
  verdict: VerdictView;
  assessment: RiskAssessment;
  summary: ReportSummary;
  findings: Finding[];
  scanner_runs: ScannerRun[];
  changed_files: ChangedFile[];
  limitations: string[];
  ai: AIView;
  simulated: string[];
  policy_hash: string | null;
  engine_version: string;
}

export interface DemoScenarioView {
  key: string;
  title: string;
  description: string;
  simulated: string[];
}

export interface AnalysisListItem {
  id: string;
  status: AnalysisStatus;
  final_verdict: Verdict | null;
  pr: PRView;
  created_at: string;
}

/** RFC 9457 problem+json body. */
export interface ProblemDetails {
  type?: string;
  title?: string;
  status?: number;
  code?: string;
  detail?: string;
}
