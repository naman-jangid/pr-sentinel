# PR Sentinel — Product and Technical Specification

> **Don't just scan code. Understand the risk.**

| | |
|---|---|
| Status | Draft v0.2 (Phase 0 — awaiting approval) |
| Last updated | 2026-12-12 |
| MVP milestone | **Wednesday 2026-12-16** — a working, demonstrable MVP beats feature count. Items marked **L** are designed for but deliberately not built before the milestone. |
| Authoritative companions | [`docs/architecture.md`](docs/architecture.md), [`docs/risk-model.md`](docs/risk-model.md), [`docs/security-model.md`](docs/security-model.md), [`docs/implementation-plan.md`](docs/implementation-plan.md) |

This document is the single source of truth for **what** PR Sentinel does. Where a topic has a dedicated document, this spec summarises it and the dedicated document is authoritative for detail. If the two disagree, fix the disagreement in the same change.

---

## 1. Purpose and scope

PR Sentinel is a **pre-merge risk intelligence platform**. It sits on top of existing open-source security scanners, correlates their output with repository-specific context (what changed, what depends on it, what is sensitive, what is tested), and produces an **evidence-backed, explainable risk assessment** for a single pull request.

It answers eight questions for a reviewer:

1. What changed?
2. What security risks were introduced?
3. Why does the risk matter?
4. Which components could be affected?
5. Are important tests missing?
6. Which findings deserve immediate attention?
7. What should the reviewer investigate?
8. Under the configured policy, should the PR be blocked, reviewed or allowed?

### 1.1 What PR Sentinel is not

- Not a replacement for SonarQube, Snyk, Dependabot, Semgrep, Gitleaks, OWASP ZAP or Socket. It consumes scanner output; it does not compete with it.
- Not a generic AI code reviewer or a chatbot that summarises diffs.
- Not an autonomous approver. The LLM never decides whether a PR is secure.
- Not a malware sandbox. It never executes PR code or installs PR dependencies.
- Not a guarantee. `LOW_RISK` means "no significant risks detected **within the analysis performed**".

### 1.2 Glossary

| Term | Meaning |
|---|---|
| **Analysis** | One execution of the pipeline against one PR at one head commit under one policy version. |
| **Finding** | A normalised, evidence-carrying observation (from a scanner, a heuristic, or the LLM). |
| **Provenance** | Where a finding came from: `scanner`, `heuristic`, `ai_hypothesis`. Never mixed. |
| **Human review status** | Reviewer judgement on a finding: `unreviewed`, `confirmed`, `false_positive`, `accepted_risk`, `needs_investigation`. "Human-confirmed" = `confirmed`. |
| **Introduced** | The finding is attributable to lines/dependencies added or changed by this PR. |
| **Pre-existing** | The finding exists in code the PR touches but was not introduced by it. |
| **Blast radius** | The set of modules and tests that transitively depend on what the PR changed. |
| **Stale dependent** | A module that uses a symbol whose definition the PR changed or removed, but which the PR did not modify. |
| **Gate** | A policy rule that forces `BLOCK` regardless of score. |
| **Floor** | A policy rule that sets a minimum verdict regardless of score. |
| **Coverage** | How much of the PR the analysis could actually examine (scanners that ran, languages supported, limits hit). |
| **Workspace** | A temporary, hardened git checkout of the PR used by scanners and repository analysis; deleted after the analysis. |

---

## 2. Users and workflows

### 2.1 Personas

- **Author** — wants to know before requesting review whether the PR carries risk they did not intend.
- **Reviewer** — wants to know where to spend limited review attention and what evidence supports each concern.
- **Team lead / maintainer** — wants consistent, configurable merge policy and a history of risk decisions.

### 2.2 Primary workflow (MVP): public PR analysis

1. User opens PR Sentinel (no signup required for public repositories).
2. User pastes `https://github.com/<owner>/<repo>/pull/<number>` and clicks **Analyze PR**.
3. Frontend validates the URL shape (Zod); backend validates it again strictly.
4. Backend creates an `analysis` in `queued` state and returns its id plus a one-time **review token**.
5. The backend runs the analysis workflow as a bounded background task (see §5.3).
6. The frontend polls progress and renders each step as it completes.
7. On completion the frontend renders the risk report.
8. The reviewer can confirm findings, mark false positives, accept risks, request investigation, or override the verdict with a written justification.

### 2.3 Demo workflow

1. User opens **Demo scenarios**.
2. User picks *Trojan Horse*, *Silent Breaker* or *Clean PR*.
3. The same pipeline runs against a synthetic fixture repository (no GitHub access). The report is clearly labelled **"Synthetic demo scenario — simulated registry metadata"** where applicable.

### 2.4 Policy workflow

1. Operator opens **Settings → Analysis policy**.
2. Operator edits weights, thresholds, gates/floors and AI mode.
3. Saving creates a **new immutable policy version**; past analyses keep the version they were scored with.

---

## 3. Functional requirements

Priorities: **M** = MVP, **L** = later (designed for, not built).

### FR-1 Submission

| ID | Requirement | P |
|---|---|---|
| FR-1.1 | Accept a public GitHub PR URL; validate and normalise strictly (see security model §3). Reject everything else. | M |
| FR-1.2 | No account required for public repositories. | M |
| FR-1.3 | Return an analysis id immediately (HTTP 202); process asynchronously. | M |
| FR-1.4 | Reuse a completed analysis for the same `(repo, pr, head_sha, policy_version, engine_version)` from the last 24 h unless `force_refresh` is set. | L |
| FR-1.5 | Run built-in demo scenarios without GitHub access. | M |
| FR-1.6 | GitHub App installation, private repositories, webhook-triggered analysis. | L |

### FR-2 Ingestion

| ID | Requirement | P |
|---|---|---|
| FR-2.1 | Fetch PR metadata (title, body, author, state, base/head refs and SHAs, labels) from the GitHub REST API. | M |
| FR-2.2 | Acquire content and diff via a hardened partial `git` fetch into a temporary workspace; diff is computed against the **merge base**, matching what GitHub shows. | M |
| FR-2.3 | Support PRs from forks (via `refs/pull/<n>/head`). | M |
| FR-2.4 | Enforce limits: repository size, changed files, diff bytes, analysed source files. On exceeding a soft limit, continue with reduced scope and record a limitation; on a hard limit, fail with a clear error code. | M |
| FR-2.5 | Detect dependency manifest and lockfile changes for **npm** (`package.json`, `package-lock.json` v2/v3) and **PyPI** (`requirements*.txt`, `pyproject.toml` PEP 621 + Poetry tables). Changes to other manifests are recorded as "unsupported manifest changed". | M |
| FR-2.6 | Handle GitHub rate limits: honour `Retry-After`/`X-RateLimit-Reset`, surface a clear error, support an optional token. | M |
| FR-2.7 | Additional ecosystems (`yarn.lock`, `pnpm-lock.yaml`, `poetry.lock`, `uv.lock`, Go, Maven). | L |

### FR-3 Deterministic security scanning

| ID | Requirement | P |
|---|---|---|
| FR-3.1 | Run Semgrep (SAST, incl. GitHub Actions rules) on changed files at head. | M |
| FR-3.2 | Run Gitleaks over **PR commits only** (`merge_base..head`), with redaction. | M |
| FR-3.3 | Run OSV-Scanner on changed lockfiles at base and head; diff results. | M |
| FR-3.4 | Run GuardDog on added/changed direct dependencies (capped count), static analysis only. | M |
| FR-3.5 | Fetch registry metadata (npm, PyPI) for added/changed dependencies. | M |
| FR-3.6 | Every scanner run records status (`succeeded`, `failed`, `timed_out`, `skipped`), tool version, duration and error. A scanner is never reported as succeeded unless it actually ran and its output parsed. | M |
| FR-3.7 | Repository-controlled scanner configuration and suppressions (`.semgrepignore`, `nosemgrep`, `.gitleaks.toml`, `.gitleaksignore`, `osv-scanner.toml`) are **ignored**; if the PR adds or modifies them, that is itself a finding. | M |
| FR-3.8 | Trivy (containers / IaC). | L |

### FR-4 Repository intelligence

| ID | Requirement | P |
|---|---|---|
| FR-4.1 | Build an in-memory import graph (NetworkX) for Python (stdlib `ast`), JavaScript and TypeScript (lightweight import extraction for `import`/`export … from`/`require`/dynamic `import()` with literal specifiers) source files at head. | M |
| FR-4.2 | Compute blast radius: transitive dependents of changed files up to a configurable depth, with path explanations. | M |
| FR-4.3 | Detect changed/removed public symbols between base and head for changed files: exact for Python (top-level functions, classes, class fields/methods via `ast`); best-effort for JS/TS exported names. Full TS interface-member diffing (tree-sitter) is **L**. | M |
| FR-4.4 | Identify stale dependents: dependents that reference a changed/removed symbol and were not modified by the PR. | M |
| FR-4.5 | Map changed source files to related tests (import graph + naming conventions) and report whether related tests were changed. **Tests are never executed.** | M |
| FR-4.6 | Classify changed files against server-side YAML sensitive-path rules (auth, authorization, payments, migrations, API contracts, CI/CD, infrastructure, environment configuration). | M |
| FR-4.7 | Identify which modules import each added/changed dependency (feeds reachability). | M |
| FR-4.8 | Detect API-contract files (OpenAPI, GraphQL schema, `.proto`) and SQL migration files by path rule (M); detect field/endpoint removals in OpenAPI (L). | M/L |
| FR-4.9 | Additional languages; tsconfig path aliases beyond `compilerOptions.paths`; monorepo workspace resolution. | L |

### FR-5 Risk engine

| ID | Requirement | P |
|---|---|---|
| FR-5.1 | Normalise all scanner and heuristic output into the common finding schema (§6.2). | M |
| FR-5.2 | Deduplicate overlapping findings (same location/vulnerability from multiple sources), preserving all sources. | M |
| FR-5.3 | Classify each finding as introduced / pre-existing / unknown. | M |
| FR-5.4 | Correlate findings into **risk groups** using deterministic rules (e.g. "suspicious new dependency imported by a payments module"). | M |
| FR-5.5 | Score six dimensions with configurable weights; produce a 0–100 score and band. | M |
| FR-5.6 | Apply gates (→ `BLOCK`) and floors (minimum verdict) so that critical issues are never averaged away. | M |
| FR-5.7 | Apply the coverage rule: an analysis with failed required scanners or insufficient coverage can never be `LOW_RISK`. | M |
| FR-5.8 | Produce a machine-readable explanation: per-dimension contributions, drivers, triggered gates/floors. | M |
| FR-5.9 | Re-score deterministically (no re-scan) after human review decisions. | M |

Full model: [`docs/risk-model.md`](docs/risk-model.md).

### FR-6 AI contextual reasoning

| ID | Requirement | P |
|---|---|---|
| FR-6.1 | Invoke the LLM conditionally (`ai_mode`: `auto` / `always` / `never`); in `auto`, skip when there are no signals that benefit from contextual reasoning, and record the skip reason. | M |
| FR-6.2 | Investigate: PR intent vs. actual change, architectural implications, breaking changes, security impact, relationships between findings, missing tests, remediation. | M |
| FR-6.3 | Output must conform to a Pydantic schema (§10); invalid output is retried once, then discarded. | M |
| FR-6.4 | Every AI insight must cite evidence (finding id, or file + line range + verbatim quote, or package name). Evidence is validated against analysis state; unverifiable claims are rejected and counted, never shown as findings. | M |
| FR-6.5 | AI may **escalate** the verdict at most to `REVIEW_REQUIRED` (configurable cap). AI can never downgrade a verdict, never trigger `BLOCK`, never suppress a deterministic finding. | M |
| FR-6.6 | Any LLM failure (timeout, quota, invalid output, missing key) leaves the deterministic report intact and is recorded. | M |
| FR-6.7 | Repository content is passed as delimited untrusted data; the LLM has no tools and cannot take actions. | M |
| FR-6.8 | Provider abstraction: Gemini implemented; others pluggable. | M (Gemini only) |

### FR-7 Risk report

The report contains: overall verdict (final, deterministic, AI-adjusted, human override — each distinguishable); risk score with dimension breakdown; deterministic executive summary (template-generated) and optional AI summary (labelled); findings grouped by risk group with provenance badges; dependency intelligence; blast radius (changed → direct dependents → transitive dependents → related tests); sensitive files affected; test observations; AI insights with validated evidence; recommended actions; evidence references; coverage, confidence and limitations; human review history. (M)

### FR-8 Human review

| ID | Requirement | P |
|---|---|---|
| FR-8.1 | Decisions on a finding: `confirm`, `false_positive`, `accept_risk`, `needs_investigation`. | M |
| FR-8.2 | Decision on the analysis: `override_verdict` to any verdict. | M |
| FR-8.3 | A written reason is mandatory for every decision. | M |
| FR-8.4 | Each decision records reviewer label, timestamp, original classification and updated classification; history is append-only. | M |
| FR-8.5 | Review requires the analysis's review token (MVP has no accounts — see decision D7 in `docs/architecture.md`). | M |
| FR-8.6 | Reviewer decisions never auto-modify policy weights. | M |
| FR-8.7 | Team workspaces, identity, aggregated feedback for prioritisation tuning. | L |

### FR-9 Policy settings

Weights, band thresholds, gates/floors (enable/disable, parameters), pre-existing factor, AI mode and AI escalation cap are configurable.

- **MVP (M):** policy lives in `backend/app/rules/policy.yaml`, validated by Pydantic at startup (weights must sum to 1.0). Each analysis stores the policy's content hash and a full snapshot, so past results stay reproducible. The Settings page shows the active policy read-only.
- **Later (L):** editing in the UI, with immutable versions stored in a `policies` table and an admin token required outside the `local` environment.

### FR-10 Evaluation

An evaluation harness runs ≥ 10 labelled fixture scenarios in three modes (scanner-only, + deterministic correlation, + LLM) and reports precision, recall, false-positive rate, verdict accuracy, evidence accuracy, latency and token usage. No accuracy figure is published without a reproducible run. (M)

### FR-11 Observability

Per-step progress and timings (`analysis_steps`), scanner runs and LLM token usage (stored on the analysis), and structured JSON logs with redaction. Analysis creation and review decisions are emitted as structured `audit` log events (M); a queryable `audit_events` table is L.

---

## 4. Non-functional requirements

| Area | Requirement |
|---|---|
| **Latency (targets, to be measured)** | p50 ≤ 90 s end-to-end without LLM for a PR ≤ 50 changed files in a repo ≤ 2,000 source files; LLM adds ≤ 30 s p50. Hard analysis timeout: 10 min. |
| **Reliability** | Scanner failure → partial analysis, not a failed one. LLM failure → deterministic report. Process restart → in-flight analyses are marked `failed` with `error_code = interrupted` and can be re-run (durable job queue is L). |
| **Security** | See [`docs/security-model.md`](docs/security-model.md). No execution of PR code; scanner subprocesses receive no application secrets; SSRF-safe by construction. |
| **Privacy** | No product telemetry. Semgrep metrics disabled. Workspaces deleted after analysis (TTL janitor as backstop). Stored evidence snippets ≤ 20 lines each; secrets always redacted. |
| **Cost** | Runs fully locally at $0 apart from optional Gemini usage. ≤ 1 LLM call per analysis (+1 retry on schema failure). Token budget per call configurable (default 32k in / 4k out). |
| **Portability** | `docker compose up` on macOS arm64 and Linux amd64. |
| **Maintainability** | Typed Python (mypy strict on `risk_engine`, `analysis`, `llm`, `schemas`), Ruff, typed TypeScript (strict). Tests alongside features. |
| **Explainability** | Every verdict traceable to findings, gates/floors and dimension contributions. |
| **Honesty** | No claim of completeness. Limitations always rendered. Heuristic signals never presented as proof. |

---

## 5. System architecture (summary)

Full detail: [`docs/architecture.md`](docs/architecture.md).

### 5.1 Runtime components

| Component | Tech | Holds secrets? | Responsibility |
|---|---|---|---|
| `frontend` | Next.js, TypeScript, Tailwind, shadcn/ui, TanStack Query | No | UI; proxies `/api/*` to `backend` via Next rewrites (same origin, no CORS). |
| `backend` | FastAPI + LangGraph, scanners installed in the same image | DB URL, Gemini key, optional GitHub token | HTTP API, validation, rate limiting; runs analyses as in-process async tasks (bounded concurrency); invokes scanners as **restricted subprocesses with a scrubbed environment**; persists results. |
| `db` | PostgreSQL 16 | — | Analyses, steps, findings, reviews. |

One Python package, one process (modular monolith). The code is structured so that a separate worker and a secret-free scanner sandbox container can be split out after the MVP without touching analysis logic (decisions D2 and D3 in `docs/architecture.md`).

### 5.2 Pipeline

```
GitHub PR ingestion → workspace + diff → [Semgrep | Gitleaks | dependency diff → (OSV | GuardDog | registry metadata) | import graph → blast radius]
  → normalisation + dedup → correlation → deterministic scoring (gates/floors)
  → (conditional) LLM reasoning → evidence validation → AI escalation (capped) → report
  → human review (async, outside the workflow) → deterministic re-score
```

### 5.3 Analysis lifecycle

`queued → running → completed | failed`, with `completeness ∈ {full, partial}` on completed analyses. `failed` is reserved for cases where no meaningful report can be produced (e.g. PR not found, workspace preparation failed, hard limit exceeded).

---

## 6. Domain model

Pydantic models in `backend/app/schemas/`. These are the contracts between workflow nodes, the API and the frontend (TypeScript types are generated from the OpenAPI schema).

### 6.1 Enumerations

```
Verdict        = LOW_RISK | REVIEW_REQUIRED | HIGH_RISK | BLOCK          (ordered)
Severity       = critical | high | medium | low | info
Confidence     = high | medium | low
Provenance     = scanner | heuristic | ai_hypothesis
ReviewStatus   = unreviewed | confirmed | false_positive | accepted_risk | needs_investigation
Introduced     = introduced | pre_existing | unknown
Category       = sast | dependency_vulnerability | supply_chain_signal | secret | ci_cd
               | configuration | interface_change | test_gap | sensitive_change
               | api_contract | scanner_tampering | intent_mismatch
ScannerName    = semgrep | gitleaks | osv_scanner | guarddog | registry_metadata
               | sentinel_rules (internal heuristics) | llm
ScannerStatus  = succeeded | failed | timed_out | skipped
AnalysisStatus = queued | running | completed | failed
```

### 6.2 Finding

```python
class EvidenceRef(BaseModel):
    kind: Literal["code", "scanner_output", "dependency_metadata", "graph_path", "pr_metadata"]
    source: ScannerName                  # which tool/heuristic produced this evidence
    file_path: str | None                # repo-relative, validated to exist in the workspace
    line_start: int | None
    line_end: int | None
    snippet: str | None                  # ≤ 20 lines, secrets redacted
    package: str | None                  # "npm:left-pad@1.3.0"
    related_finding_id: str | None
    detail: str                          # human-readable, e.g. "imported by src/billing/invoice.py"

class Finding(BaseModel):
    id: UUID
    display_id: str                      # "F7" — short, stable within an analysis; used by the LLM
    fingerprint: str                     # stable hash for dedup / cross-analysis comparison
    provenance: Provenance
    sources: list[ScannerName]           # >1 after dedup merge
    rule_id: str | None                  # scanner rule / heuristic id
    category: Category
    severity: Severity
    confidence: Confidence
    title: str
    description: str
    file_path: str | None
    line_start: int | None
    line_end: int | None
    package_name: str | None
    package_ecosystem: Literal["npm", "pypi"] | None
    package_version: str | None
    vulnerability_id: str | None         # as reported by the scanner; never invented
    vulnerability_aliases: list[str]
    introduced: Introduced
    evidence: list[EvidenceRef]          # ≥ 1
    remediation: str | None              # only if the source provides it or a rule template defines it
    risk_group_ids: list[UUID]
    review_status: ReviewStatus          # derived from the latest review decision
    ai_validation: Literal["validated", "rejected"] | None   # only for ai_hypothesis
```

Fields that a source does not provide stay `None`. They are never filled in by guesswork.

### 6.3 Other core models (abridged)

```python
class PRRef:            owner, repo, number, url
class PRMetadata:       PRRef + title, body (truncated), author, state, base_ref, head_ref,
                        base_sha, head_sha, merge_base_sha, labels, created_at, is_fork
class ChangedFile:      path, previous_path, status(added|modified|removed|renamed), additions,
                        deletions, language, is_test, is_generated, sensitive_categories[],
                        is_manifest, is_lockfile
class DependencyChange: ecosystem, name, old_version, new_version,
                        change_type(added|removed|upgraded|downgraded|changed_spec),
                        manifest_path, lockfile_path, is_direct, is_dev,
                        importers[] (repo-relative module paths), metadata: PackageMetadata | None
class PackageMetadata:  source(registry|fixture), first_published_at, version_published_at,
                        latest_version, maintainer_count, maintainers_changed: bool | None,
                        has_install_scripts: bool | None, repository_url, fetched_at, status
class ScannerRun:       scanner, tool_version, status, started_at, duration_ms, exit_code,
                        findings_count, error_message, targets_count
class BlastRadius:      changed_nodes[], dependents: [{path, depth, via_path[], is_test,
                        sensitive_categories[]}], changed_symbols[], stale_dependents[],
                        related_tests[], graph_stats{files_parsed, parse_failures, truncated}
class RiskGroup:        id, rule_id, title, explanation, finding_ids[], severity
class RiskAssessment:   score (0–100), band, dimensions[{key, weight, score, contribution,
                        driver_finding_ids[]}], gates_triggered[], floors_triggered[],
                        coverage{level, failed_scanners[], unsupported_files, notes[]},
                        deterministic_verdict, ai_adjusted_verdict, final_verdict
class AIAnalysis:       see §10
class Report:           assembled view returned by GET /report (see §8)
```

---

## 7. Database model (PostgreSQL)

SQLAlchemy 2.x ORM (async, asyncpg), Alembic migrations. All ids UUID. All timestamps `timestamptz` UTC.

**MVP principle:** four tables. Anything that is only ever read as part of one analysis's report is stored as validated JSONB on `analyses`. Things that are filtered, reviewed or counted independently (findings, steps, review decisions) get their own tables.

| Table | Key columns | Notes |
|---|---|---|
| `analyses` | `id`, `source_type` (`github`/`fixture`), `owner`, `repo`, `pr_number`, `pr_url`, `scenario_key`, `status`, `completeness`, `error_code`, `error_message`, `base_sha`, `head_sha`, `merge_base_sha`, `engine_version`, `policy_hash`, `policy_snapshot` JSONB, `ai_mode`, `ai_status` (`not_requested`/`skipped`/`succeeded`/`failed`), `ai_skip_reason`, `risk_score`, `deterministic_verdict`, `ai_adjusted_verdict`, `final_verdict`, `review_token_hash`, `requester_ip_hash`, `created_at`, `started_at`, `completed_at` | Scalar columns for anything filtered or listed. |
| ″ (JSONB columns) | `pr_metadata`, `changed_files`, `dependency_changes`, `scanner_runs`, `blast_radius`, `risk_groups`, `assessment`, `ai_analysis` (incl. rejected claims + validation errors), `llm_usage` (provider, model, prompt version, tokens, latency), `coverage`, `limitations`, `summary` | Each column has a Pydantic model; written once at the end of the workflow. No file contents stored. |
| `analysis_steps` | `id`, `analysis_id` FK, `node`, `status` (`pending`/`running`/`succeeded`/`failed`/`skipped`), `started_at`, `finished_at`, `duration_ms`, `message` | Drives the progress UI and latency metrics. |
| `findings` | All §6.2 fields; `evidence` JSONB; `sources` text[]; `vulnerability_aliases` text[]; `analysis_id` FK; unique `(analysis_id, display_id)`; index `(analysis_id, provenance)` | `review_status` denormalised from the latest decision. AI insights that **passed** validation are stored here with `provenance = ai_hypothesis`. |
| `review_decisions` | `id`, `analysis_id` FK, `finding_id` FK nullable, `decision`, `new_verdict` nullable, `reason` (non-empty), `reviewer_label`, `original_classification`, `updated_classification`, `created_at` | Append-only. |

Later (L): `policies` (versioned, UI-editable), `analysis_jobs` (durable queue), `audit_events`, `llm_calls`, and splitting `changed_files`/`dependency_changes` into tables once cross-analysis queries are needed.

---

## 8. API contracts

Base path `/api/v1`. JSON only. Errors use RFC 9457 `application/problem+json` with a stable `code`:

```json
{ "type": "about:blank", "title": "Invalid pull request URL", "status": 400,
  "code": "invalid_pr_url", "detail": "Expected https://github.com/<owner>/<repo>/pull/<number>" }
```

| Method | Path | Purpose | Auth |
|---|---|---|---|
| GET | `/health/live` | Process up | — |
| GET | `/health/ready` | DB reachable, migrations current, scanner binaries present + versions | — |
| POST | `/analyses` | Create (or reuse) an analysis | rate-limited |
| GET | `/analyses/{id}` | Status, progress steps, headline verdict | — (unguessable id) |
| GET | `/analyses/{id}/report` | Full report (409 if not completed) | — |
| GET | `/analyses/{id}/findings` | Filter: `provenance`, `severity`, `category`, `introduced`, `review_status` | — |
| GET | `/analyses/{id}/findings/{finding_id}` | Finding detail with evidence and review history | — |
| POST | `/analyses/{id}/reviews` | Submit a review decision | `X-Review-Token` |
| GET | `/analyses/{id}/reviews` | Review history | — |
| GET | `/analyses` | Recent analyses | only when `ENABLE_ANALYSIS_LISTING=true` (default in `local`) |
| GET | `/demo/scenarios` | List demo scenarios | — |
| POST | `/demo/scenarios/{key}/analyses` | Run a demo scenario | rate-limited |
| GET | `/policies/active` | Active policy (read-only in MVP) | — |

### 8.1 `POST /analyses`

Request:
```json
{ "pr_url": "https://github.com/example-org/example-repo/pull/42",
  "options": { "ai_mode": "auto", "force_refresh": false } }
```
Response `202 Accepted` (or `200 OK` with `"reused": true`):
```json
{ "analysis_id": "0b6c…", "status": "queued", "reused": false,
  "review_token": "rt_…(returned once, store client-side)",
  "links": { "self": "/api/v1/analyses/0b6c…", "report": "/api/v1/analyses/0b6c…/report" } }
```
Errors: `400 invalid_pr_url`, `404 pr_not_found` (only if checked synchronously; otherwise the analysis fails with this code), `429 rate_limited` (with `Retry-After`), `503 queue_full`.

### 8.2 `GET /analyses/{id}`

```json
{ "id": "0b6c…", "status": "running", "completeness": null,
  "pr": { "owner": "example-org", "repo": "example-repo", "number": 42, "title": "…",
          "author": "…", "head_sha": "…", "url": "…" },
  "source_type": "github",
  "steps": [ { "node": "ingest_pr", "status": "succeeded", "duration_ms": 640 },
             { "node": "run_semgrep", "status": "running" } ],
  "verdict": null, "created_at": "…" }
```

### 8.3 `GET /analyses/{id}/report` (abridged)

```json
{ "verdict": { "final": "HIGH_RISK", "deterministic": "HIGH_RISK",
               "ai_adjusted": null, "human_override": null },
  "score": { "value": 45, "band": "REVIEW_REQUIRED",
             "dimensions": [ { "key": "dependency_reputation", "weight": 0.20, "score": 84,
                               "contribution": 16.8, "driver_finding_ids": ["F2", "F3"] } ] },
  "gates_triggered": [],
  "floors_triggered": [ { "rule_id": "supply_chain.corroborated", "min_verdict": "HIGH_RISK",
                          "explanation": "…", "finding_ids": ["F2", "F3", "F4"] } ],
  "summary": { "deterministic": "…template text…", "ai": "…or null…" },
  "risk_groups": [ … ], "findings": [ … ], "dependencies": [ … ],
  "blast_radius": { … }, "sensitive_files": [ … ], "test_observations": [ … ],
  "ai": { "status": "succeeded", "model": "…", "insights": [ … ], "rejected_claims": 2,
          "tokens": { "input": 18234, "output": 1210 } },
  "recommended_actions": [ { "text": "…", "finding_ids": ["F2"] } ],
  "coverage": { "level": "high", "failed_scanners": [], "notes": [] },
  "limitations": [ "Tests were not executed.", "Reachability is import-level, not call-graph." ],
  "reviews": [ … ],
  "policy": { "hash": "sha256:…" }, "engine_version": "0.1.0", "is_demo": false }
```

### 8.4 `POST /analyses/{id}/reviews`

```json
{ "target": { "type": "finding", "finding_id": "…" },
  "decision": "false_positive",
  "reason": "Fixture key used only in unit tests; not a real credential.",
  "reviewer_label": "reviewer-1" }
```
or `{ "target": { "type": "analysis" }, "decision": "override_verdict", "new_verdict": "REVIEW_REQUIRED", "reason": "…" }`.

Header `X-Review-Token: rt_…`. `target.finding_id` is the display id (`"F3"`). Response `201`: `{ "review": { "review_id", "finding_id", "decision", "new_verdict", "reason", "original_classification", "updated_classification", "created_at" }, "finding_status", "risk_score", "final_verdict" }`. The engine re-scores stored findings with the analysis's policy snapshot and re-applies the stored AI escalation; an override is kept separately as `human_override`. Errors: `401 invalid_review_token`, `404 finding_not_found`, `409 analysis_not_completed`, `422 reason_required | invalid_decision`.

---

## 9. Risk scoring (summary)

Authoritative: [`docs/risk-model.md`](docs/risk-model.md).

- Six dimensions, each 0–100, aggregated with configurable weights (initial, **experimental**): vulnerability severity 25%, exploitability/reachability 20%, dependency reputation 20%, code-change risk 15%, secret exposure 10%, CI/CD & configuration 10%.
- Within a dimension, items are combined with a saturating "noisy-OR" so that many small signals accumulate without exceeding 100 and one strong signal dominates.
- Score bands (initial, to be calibrated): `< 20` LOW_RISK, `20–49` REVIEW_REQUIRED, `≥ 50` HIGH_RISK. `BLOCK` is only reachable via gates.
- **Gates** (→ BLOCK): introduced high-confidence secret outside test paths; OSV known-malicious package (`MAL-` advisory); introduced critical, reachable vulnerability.
- **Floors** (minimum verdict): corroborated supply-chain signals → HIGH_RISK; stale dependents of a changed interface → REVIEW_REQUIRED / HIGH_RISK; sensitive change without related test changes → REVIEW_REQUIRED; scanner-suppression changes → REVIEW_REQUIRED; dangerous CI triggers → HIGH_RISK; incomplete coverage → at least REVIEW_REQUIRED.
- Final verdict = max(score band, gates, floors, capped AI escalation); human override recorded separately and displayed as such.

---

## 10. AI reasoning contract

```python
class AIEvidence(BaseModel):
    finding_id: str | None          # must match an existing display_id ("F7")
    file_path: str | None           # must be a changed file or a blast-radius node
    line_start: int | None          # must lie within the provided excerpt for that file
    line_end: int | None
    quote: str | None               # ≤ 300 chars; must match the file content at those lines
    package: str | None             # must match a dependency change ("npm:name")

class AIInsight(BaseModel):
    type: Literal["intent_mismatch", "breaking_change", "security_impact",
                  "missing_tests", "finding_relationship", "remediation"]
    title: str                      # ≤ 120 chars
    explanation: str                # ≤ 1,200 chars; must state how evidence supports the claim
    severity_suggestion: Literal["info", "low", "medium", "high"]
    confidence: Literal["low", "medium", "high"]
    evidence: list[AIEvidence]      # min 1
    reviewer_questions: list[str]   # ≤ 3

class AIAnalysis(BaseModel):
    pr_intent_summary: str
    intent_alignment: Literal["aligned", "partially_aligned", "misaligned", "unclear"]
    insights: list[AIInsight]       # ≤ 10
    recommended_actions: list[str]  # ≤ 8
    uncertainty_notes: list[str]
```

Validation (deterministic, `llm/evidence_validator.py`):
- Each referenced `finding_id`, `file_path`, `package` must exist in the analysis state.
- Line ranges must fall inside the excerpt that was actually sent to the model.
- `quote` must match the workspace file content at that range after whitespace normalisation.
- Vulnerability ids mentioned in the explanation text must exist in scanner output.
- Insights failing any check are `rejected`; they are stored for evaluation and counted in the report ("2 AI claims were discarded because their evidence could not be verified"), never shown as findings.
- An insight with only partially valid evidence keeps only the valid references; if none remain it is rejected.

---

## 11. Security requirements (summary)

Authoritative: [`docs/security-model.md`](docs/security-model.md). Highlights:

- Strict PR URL grammar; outbound URLs are **constructed** from parsed components, never fetched from user input (SSRF-safe by construction) plus an outbound host allowlist.
- No execution of PR code; no installation of PR dependencies; GuardDog performs static analysis on downloaded archives only.
- Scanner subprocesses get a scrubbed environment (no application secrets), run with timeouts and resource limits, inside a non-root container with dropped capabilities. A separate secret-free sandbox container is the first post-MVP hardening step.
- Hardened git: no hooks, no submodules, no LFS smudge, symlinks checked out as plain files, HTTPS only.
- Repository-controlled scanner suppressions ignored.
- Rate limiting, queue caps, size limits, timeouts on every external call and subprocess.
- Untrusted content rendered as text only in the UI (no `dangerouslySetInnerHTML`, no raw HTML markdown).
- LLM: untrusted-data framing, no tools, schema-constrained output, evidence validation, escalation-only influence.
- Secrets: env-based config, redaction in logs, Gitleaks `--redact`, `.env` never committed.

---

## 12. Acceptance criteria (MVP)

1. A user can paste a public GitHub PR URL and receive a completed report without signing in; invalid URLs are rejected with a clear message.
2. All four scanners run inside the backend container for a supported PR; each scanner's real status and version is visible in the report; a simulated scanner failure produces a `partial` analysis that is not `LOW_RISK`.
3. The report distinguishes scanner findings, heuristic signals, AI hypotheses and human-confirmed findings in both the UI and the database.
4. Introduced vs pre-existing is shown for every finding where determinable, `unknown` otherwise.
5. Scenario A (*Trojan Horse*) produces `HIGH_RISK` driven by corroborated supply-chain signals, with per-signal evidence and uncertainty notes, and recommends investigation (not "malware found").
6. Scenario B (*Silent Breaker*) produces ≥ `REVIEW_REQUIRED` with the changed symbol, stale dependents, dependency paths and un-updated related tests.
7. Scenario C (*Clean PR*) produces `LOW_RISK` with no manufactured findings, evidence of updated tests, and explicit limitations.
8. With `GEMINI_API_KEY` unset, every scenario still completes with a deterministic report and `ai_status = skipped` (reason: not configured).
9. A deliberately fabricated AI citation (unit-tested with a stubbed provider) is rejected by the evidence validator.
10. A reviewer with the review token can mark a finding false positive with a reason; the score is recomputed and both classifications are stored.
11. The evaluation harness runs ≥ 10 scenarios in three modes and writes a metrics report; `docs/evaluation.md` reports only measured numbers.
12. `docker compose up` brings up the full stack locally; CI runs backend and frontend tests.

---

## 13. MVP boundaries

**In (by Wednesday 2026-12-16):** public GitHub PRs (unauthenticated or with optional token); npm + PyPI dependency intelligence; Python/JS/TS import graph; four scanners + registry metadata; deterministic risk engine; Gemini via provider abstraction; one LangGraph workflow; review with capability token; file-based, hashed policy; three demo scenarios; ≥ 10 evaluation cases; Docker Compose; GitHub Actions CI.

**Out (designed for, not built):** user accounts and teams; GitHub App, webhooks, PR comments, status checks; private repositories; separate scanner sandbox container and durable job queue; policy editing UI; analysis reuse cache; additional LLM providers; tree-sitter parsing; call-graph reachability; executing tests; Trivy; graph database; Redis/Kafka; vector search; automatic weight tuning; egress-proxy enforcement.

---

## 14. Future roadmap

1. **GitHub App** — installation flow, private repos (with explicit data-handling consent; paid-tier LLM or local model only), webhook-triggered analysis, PR comment + status check publishing.
2. **Merge policies** — per-repository policy, required-reviewer rules, status-check enforcement.
3. **Team workspaces** — identity, review history across PRs, risk trends.
4. **Deeper analysis** — call-graph reachability for selected ecosystems, more languages via tree-sitter, monorepo workspace resolution, Trivy for containers/IaC.
5. **Feedback-informed prioritisation** — aggregate reviewer decisions into suggested (human-approved) policy adjustments.
6. **Isolation** — secret-free scanner sandbox container, then an egress-allowlisting proxy and per-analysis ephemeral sandboxes (containers or microVMs).

---

## 15. Open questions (need a decision before or during Phase 1)

| # | Question | Proposed default |
|---|---|---|
| Q1 | Is running scanners as restricted subprocesses inside the backend container acceptable for the MVP, with the separate sandbox as the first post-MVP hardening step? | Yes (decision D3). |
| Q2 | Are Python + JS/TS sufficient for repository intelligence in the MVP? | Yes. |
| Q3 | Should a suspicious-but-unconfirmed dependency ever `BLOCK` by default? | No — `HIGH_RISK`; teams may enable a stricter gate in policy. |
| Q4 | Should AI escalation be allowed at all by default? | Yes, capped at `REVIEW_REQUIRED`. |
| Q5 | Semgrep rule source: Semgrep Registry packs (pinned at image build) vs. only the OSS `semgrep-rules` repository? | Registry packs pinned at build time; revisit before any hosted/commercial use because of the Semgrep Rules License. |
| Q6 | Hosted deployment target for Phase 9? | Decide in Phase 9; local-first until then. |
