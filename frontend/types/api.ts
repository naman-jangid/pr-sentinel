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
  | "intent_mismatch"
  | "change_size";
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
  /** not_configured | disabled_by_request | low_signal | not_implemented | ... */
  skip_reason: string | null;
  /** Set when status == failed. */
  error: string | null;
  result: AIResult | null;
}

// --- AI reasoning (backend/app/schemas/ai.py) -------------------------------

export type InsightType =
  | "intent_mismatch"
  | "breaking_change"
  | "security_impact"
  | "missing_tests"
  | "finding_relationship"
  | "remediation";
export type IntentAlignment = "aligned" | "partially_aligned" | "misaligned" | "unclear";

export interface AIEvidence {
  finding_id: string | null;
  file_path: string | null;
  line_start: number | null;
  line_end: number | null;
  quote: string | null;
  package: string | null;
}

export interface ValidatedInsight {
  id: string;
  type: InsightType;
  title: string;
  explanation: string;
  severity_suggestion: "info" | "low" | "medium" | "high";
  confidence: Confidence;
  evidence: AIEvidence[];
  reviewer_questions: string[];
  status: "validated" | "rejected";
  rejection_reasons: string[];
  dropped_references: number;
}

export interface TokenUsage {
  input: number | null;
  output: number | null;
}

export interface AIResult {
  model: string;
  prompt_version: string;
  pr_intent_summary: string;
  intent_alignment: IntentAlignment;
  insights: ValidatedInsight[];
  recommended_actions: string[];
  uncertainty_notes: string[];
  rejected_claims: number;
  escalated_to: Verdict | null;
  escalation_insight_ids: string[];
  usage: TokenUsage;
  context_truncated: boolean;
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

export interface PackageRisk {
  ecosystem: string;
  name: string;
  package_risk: number;
  reach: number | null;
  finding_ids: string[];
}

export interface RiskAssessment {
  score: number;
  display_score: number;
  band: Verdict;
  dimensions: DimensionScore[];
  triggers: RuleTrigger[];
  coverage: Coverage;
  packages: PackageRisk[];
  deterministic_verdict: Verdict;
  ai_adjusted_verdict: Verdict | null;
  final_verdict: Verdict;
}

export interface RiskGroup {
  id: string;
  rule_id: string;
  title: string;
  explanation: string;
  finding_ids: string[];
  severity: string;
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
  | "pr_metadata"
  | "heuristic"
  | "sensitive_path"
  | "stale_dependent"
  | "test_mapping"
  | "package_signal";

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
  /** Risk-model item value for heuristic findings; null = severity x confidence. */
  signal_weight: number | null;
  /** Import-level reachability factor (0-1), set during correlation. */
  reach: number | null;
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

// --- Dependency intelligence (backend/app/schemas/deps.py) -------------------

export type Ecosystem = "npm" | "pypi";
export type ChangeType = "added" | "removed" | "upgraded" | "downgraded" | "changed_spec";
export type SignalCategory =
  | "install_time_execution"
  | "obfuscation"
  | "exfiltration"
  | "network"
  | "process_execution"
  | "metadata_anomaly";

export interface PackageMetadata {
  source: "registry" | "fixture";
  status: "ok" | "not_found" | "failed";
  first_published_at: string | null;
  version_published_at: string | null;
  latest_version: string | null;
  maintainer_count: number | null;
  maintainers_changed: boolean | null;
  has_install_scripts: boolean | null;
  install_scripts: Record<string, string>;
  repository_url: string | null;
  fetched_at: string | null;
  error: string | null;
}

export interface PackageSignal {
  signal_id: string;
  category: SignalCategory;
  weight: number;
  source: "guarddog" | "registry_metadata" | "sentinel_rules";
  evidence: string;
  file_path: string | null;
  simulated: boolean;
}

export interface DependencyChange {
  ecosystem: Ecosystem;
  name: string;
  old_version: string | null;
  new_version: string | null;
  change_type: ChangeType;
  manifest_path: string | null;
  lockfile_path: string | null;
  is_direct: boolean;
  is_dev: boolean;
  importers: string[];
  metadata: PackageMetadata | null;
  signals: PackageSignal[];
  package_risk: number;
}

// --- Repository intelligence (backend/app/schemas/repo.py) ------------------

export interface SensitiveFile {
  path: string;
  categories: string[];
  weight: number;
}

export interface Dependent {
  path: string;
  depth: number;
  via_path: string[];
  is_test: boolean;
  sensitive_categories: string[];
}

export interface ChangedSymbol {
  file_path: string;
  name: string;
  kind: "function" | "class" | "method" | "field" | "variable" | "export";
  change: "removed" | "signature_changed" | "added";
  before: string | null;
  after: string | null;
}

export interface StaleDependent {
  path: string;
  imports_from: string;
  symbols: string[];
  lines: number[];
  is_test: boolean;
  sensitive_categories: string[];
}

export interface RelatedTest {
  path: string;
  for_file: string;
  reason: "imports" | "naming";
  updated: boolean;
}

export interface GraphStats {
  files_parsed: number;
  parse_failures: number;
  truncated: boolean;
  edges: number;
  languages: Record<string, number>;
}

export interface BlastRadius {
  changed_nodes: string[];
  dependents: Dependent[];
  changed_symbols: ChangedSymbol[];
  stale_dependents: StaleDependent[];
  related_tests: RelatedTest[];
  untested_changes: string[];
  sensitive_files: SensitiveFile[];
  package_importers: Record<string, string[]>;
  graph_stats: GraphStats;
  notes: string[];
}

// --- Human review (backend/app/schemas/api.py) -------------------------------

export type ReviewDecisionType =
  | "confirm"
  | "false_positive"
  | "accept_risk"
  | "needs_investigation"
  | "override_verdict";

export type ReviewTarget = { type: "finding"; finding_id: string } | { type: "analysis" };

export interface CreateReviewRequest {
  target: ReviewTarget;
  decision: ReviewDecisionType;
  reason: string;
  new_verdict: Verdict | null;
  reviewer_label: string | null;
}

export interface ReviewView {
  review_id: string;
  /** Display id ("F3"); null for analysis-level decisions. */
  finding_id: string | null;
  decision: ReviewDecisionType;
  new_verdict: Verdict | null;
  reason: string;
  reviewer_label: string | null;
  original_classification: string;
  updated_classification: string;
  created_at: string;
}

export interface CreateReviewResponse {
  review: ReviewView;
  finding_status: ReviewStatus | null;
  risk_score: number;
  final_verdict: Verdict;
}

export interface HumanOverrideView {
  verdict: Verdict;
  reason: string;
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
  dependency_changes: DependencyChange[];
  blast_radius: BlastRadius | null;
  risk_groups: RiskGroup[];
  reviews: ReviewView[];
  human_override: HumanOverrideView | null;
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

// --- Policy (GET /policies/active, backend/app/risk_engine/policy.py) --------

export interface Policy {
  name: string;
  weights: Record<DimensionKey, number>;
  bands: { review_required: number; high_risk: number };
  factors: { preexisting: number; test_path_secret: number };
  blast_radius: { max_depth: number; stale_dependents_high_risk: number };
  gates: Record<string, boolean>;
  floors: Record<string, boolean | Verdict | null>;
  ai: { mode: AIMode; max_escalation: Verdict };
}

export interface ActivePolicyResponse {
  hash: string;
  policy: Policy;
}

/** RFC 9457 problem+json body. */
export interface ProblemDetails {
  type?: string;
  title?: string;
  status?: number;
  code?: string;
  detail?: string;
}
