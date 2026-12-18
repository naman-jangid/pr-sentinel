# PR Sentinel — Architecture

A browser sends a pull request URL or demo name to FastAPI. The backend runs the checks, records progress and saves the report in PostgreSQL. The browser reads progress and results through the same API.

See the [requirements](../SPEC.md), [scoring rules](risk-model.md) and [security controls](security-model.md) for details.

## 1. Principles

1. **Keep deployment simple.** Docker Compose starts the frontend, backend and database. The backend runs the workflow in one process with separate modules for each task.
2. **Make decisions repeatable.** The same findings and policy produce the same base verdict. The report shows AI adjustments and reviewer decisions separately.
3. **Keep scoring easy to test.** The functions in `analysis/` and `risk_engine/` take typed inputs. They do no file, network or database work.
4. **Show what failed.** If a scanner fails, the report explains the gap. If Gemini fails, the base verdict still stands. Errors while fetching a PR, preparing its files, reading the diff or generating the report stop the analysis.
5. **Treat external content as data.** PR text, code, package metadata and AI output cannot give instructions to the application.

## 2. Runtime view

```
 Browser
   │  (same origin; Next.js rewrites /api/* → backend)
   ▼
┌───────────────┐      ┌──────────────────────────────────────────────────────────┐      ┌──────────────┐
│ frontend      │ ───▶ │ backend (FastAPI)                                        │ ───▶ │ db           │
│ Next.js / TS  │      │  api/ ─▶ services/ ─▶ workflow/ (LangGraph, in-process)  │      │ PostgreSQL 16│
│ shadcn, TQ    │      │                         │                                │      └──────────────┘
└───────────────┘      │      ┌──────────────────┼───────────────────┐            │
                       │      ▼                  ▼                   ▼            │
                       │  ingestion/        scanners/ (subprocess,  llm/ (Gemini) │
                       │  GitHub REST +     scrubbed env, limits):  ─▶ Google API │
                       │  hardened git      semgrep, gitleaks,                    │
                       │  ─▶ github.com     osv-scanner, guarddog                 │
                       │                    ─▶ registries, OSV API                │
                       └──────────────────────────────────────────────────────────┘
```

| Service | Image | Ports | Secrets |
|---|---|---|---|
| `db` | `postgres:16-alpine` | 5432 (localhost only) | `POSTGRES_PASSWORD` |
| `backend` | `backend/Dockerfile` — Python 3.15 slim (trixie) + uv 0.13.15 + pinned scanners on a uv-managed CPython 3.13, non-root | 8000 | `DATABASE_URL`, `GEMINI_API_KEY` (optional), `GITHUB_TOKEN` (optional) |
| `frontend` | `frontend/Dockerfile` (or `pnpm dev` locally) | 3000 | none |

## 3. Request lifecycle

1. `POST /api/v1/analyses` → validate URL → per-IP quota check (DB count) → insert `analyses(status=queued)` → return `202` + review token.
2. `services.analysis_runner.submit(id)` schedules an `asyncio` task guarded by a semaphore (`MAX_CONCURRENT_ANALYSES`, default 2). Excess requests stay `queued` in memory order; above `MAX_QUEUED_ANALYSES` the API returns `503 queue_full`.
3. The task runs the LangGraph workflow (§5). Each node writes an `analysis_steps` row on start and finish.
4. `generate_report` persists findings + JSONB report sections in one transaction and sets `status=completed`.
5. The workspace directory is deleted in a `finally` block. A startup hook marks any `running`/`queued` analyses from a previous process as `failed(interrupted)` and removes orphaned workspaces.
6. Frontend polls `GET /analyses/{id}` every 2 s (TanStack Query `refetchInterval`) until terminal, then loads `/report`.

## 4. Backend module layout and dependency rules

```
backend/
├── pyproject.toml / uv.lock / alembic.ini / Dockerfile
├── migrations/                 Alembic
├── app/
│   ├── main.py                 FastAPI app factory, lifespan (startup recovery)
│   ├── api/                    routers: health, analyses, reviews, demo, policies
│   ├── core/                   config (pydantic-settings), logging (structlog + redaction),
│   │                           errors (problem+json), pr_url (parser), http (allowlisted client),
│   │                           rate_limit
│   ├── schemas/                Pydantic domain + API models (SPEC §6) — the shared contract
│   ├── models/                 SQLAlchemy ORM (SPEC §7)
│   ├── persistence/            async session, query helpers
│   ├── ingestion/              PRSource protocol; github.py (REST metadata), fixture.py,
│   │                           workspace.py (hardened git), diff.py (unified diff → ChangedFile/hunks)
│   ├── scanners/               runner.py (safe subprocess); semgrep.py, gitleaks.py, osv.py,
│   │                           guarddog.py, registry.py — each: build argv + parse → list[Finding]
│   ├── analysis/               dependencies.py (manifest/lockfile diff), imports_python.py,
│   │                           imports_js.py, graph.py (NetworkX), symbols.py, blast_radius.py,
│   │                           sensitive_paths.py, tests_map.py, heuristics.py (CI/config rules)
│   ├── risk_engine/            normalize.py, dedupe.py, correlate.py, score.py, policy.py, explain.py
│   ├── llm/                    provider.py (Protocol), gemini.py, context.py (budgeted packing),
│   │                           prompts.py (versioned), validator.py (evidence validation)
│   ├── workflow/               state.py, nodes.py, graph.py, tracking.py (step recording)
│   ├── services/               analysis_runner.py, report.py, reviews.py, demo.py
│   └── rules/                  policy.yaml, sensitive_paths.yaml, supply_chain_signals.yaml,
│                               gitleaks.toml, semgrep/ (pinned rule packs + custom rules)
└── tests/                      unit/, integration/ (DB, scanners), workflow/, e2e/ (fixtures)
```

**Import rules** (enforced by review; an import-linter check can be added later):

| Module | May import | Must not import |
|---|---|---|
| `schemas` | stdlib, pydantic | anything in `app` |
| `analysis`, `risk_engine` | `schemas`, stdlib, networkx, yaml | `persistence`, `models`, `llm`, `api`, network/subprocess |
| `scanners` | `schemas`, `core` | `persistence`, `llm`, `risk_engine` |
| `llm` | `schemas`, `core` | `risk_engine.score`, `persistence` |
| `workflow` | everything above | `api` |
| `api` | `services`, `schemas`, `core` | `workflow` internals |

Structure differences from the original proposal, and why:
- `workflow/` instead of `agents/`, because there are no autonomous agents, only one deterministic graph with one LLM node.
- `persistence/` instead of `repositories/`, to avoid confusion with git repositories.
- `ingestion/` instead of `github/`, because it also hosts the fixture source.
- `fixtures/` replaces `sample-repositories/`, because each scenario keeps its base tree, head tree, PR metadata and expected labels in one place.

## 5. LangGraph workflow

One `StateGraph`, async nodes, no checkpointer (D5).

```
START
  └─ ingest_pr ─ prepare_workspace ─ analyze_diff ─┬─ run_semgrep ───────────────────────────┐
                                                   ├─ run_gitleaks ──────────────────────────┤
                                                   ├─ analyze_dependency_changes ─┬─ run_osv ─┤
                                                   │                              ├─ run_guarddog
                                                   │                              └─ fetch_package_metadata
                                                   └─ build_import_graph ─ calculate_blast_radius
                                                                                              │
          (join: add_edge([...all leaf nodes...], "correlate_findings") waits for every branch)
                                                                                              ▼
                                       correlate_findings ─ calculate_risk_score ─ route_ai?
                                                         ├─ yes ─ contextual_llm_analysis ─ validate_evidence ─┐
                                                         └─ no ────────────────────────────────────────────────┴─ generate_report ─ END
```

### 5.1 State (abridged)

```python
class AnalysisState(TypedDict, total=False):
    analysis_id: UUID
    request: AnalysisRequest                 # source (github|fixture), ai_mode, policy snapshot
    pr: PRMetadata
    workspace: Workspace                     # paths: repo/ (head checkout), base/ (changed files at merge base)
    changed_files: list[ChangedFile]
    hunks: dict[str, list[Hunk]]
    dependency_changes: list[DependencyChange]
    graph: ImportGraph                       # in-memory NetworkX wrapper (fine without checkpointer)
    blast_radius: BlastRadius
    raw_findings: Annotated[list[Finding], operator.add]      # reducer for parallel branches
    scanner_runs: Annotated[list[ScannerRun], operator.add]
    node_errors: Annotated[list[NodeError], operator.add]
    findings: list[Finding]                  # normalised + deduped
    risk_groups: list[RiskGroup]
    assessment: RiskAssessment
    ai_analysis: AIAnalysis | None
    ai_status: str
    report: Report
```

### 5.2 Nodes

| Node | Does | On failure |
|---|---|---|
| `ingest_pr` | GitHub REST `GET /repos/{o}/{r}/pulls/{n}` + `GET /repos/{o}/{r}` (size check), or load fixture `pr.json` | **fatal** (`pr_not_found`, `rate_limited`, `repo_too_large`) |
| `prepare_workspace` | Hardened partial clone, fetch `refs/pull/n/head`, compute merge base, checkout head, export base copies of changed files | **fatal** (`workspace_failed`, `timeout`) |
| `analyze_diff` | `git diff --numstat` + unified diff merge-base..head → `ChangedFile`s, hunks, languages, test/generated flags, sensitive categories; limits | **fatal** if hard limit hit; soft limits → limitation |
| `run_semgrep` | Changed files at head with pinned rules, `--disable-nosem`, metrics off | soft: `ScannerRun(failed)` |
| `run_gitleaks` | PR commit range, server config, redaction | soft |
| `analyze_dependency_changes` | Parse manifests/lockfiles at base vs head → `DependencyChange`s; detect unsupported manifests | soft |
| `run_osv` | Changed lockfiles at base and head; diff vulnerabilities → introduced/pre-existing | soft |
| `run_guarddog` | Added/upgraded direct deps (cap 8, prod first) | soft |
| `fetch_package_metadata` | npm / PyPI JSON (or fixture `registry.json`) | soft |
| `build_import_graph` | Parse Python/JS/TS files at head (caps: 5,000 files, 1 MB/file) | soft; `graph_stats.truncated` |
| `calculate_blast_radius` | Reverse BFS from changed files; symbol diff; stale dependents; related tests; dependency importers | soft |
| `correlate_findings` | Normalise + dedupe + heuristics (CI/config/tampering/test gaps) + correlation rules | must not fail; bugs surface as errors |
| `calculate_risk_score` | Dimension scores, gates, floors, coverage rule → deterministic verdict | must not fail |
| `contextual_llm_analysis` | Build budgeted context, call provider once (+1 retry on schema error) | soft → `ai_status=failed` |
| `validate_evidence` | Validate every AI citation; apply capped escalation | soft → AI output discarded |
| `generate_report` | Template summary, recommended actions, limitations; persist all in one transaction | fatal (DB) |

A scanner timeout is recorded as a result. The Gemini client can retry network errors and HTTP 500, 502, 503 or 504 twice. It does not retry quota errors (429) or read timeouts.

### 5.3 AI routing (`route_ai`)

The browser offers **Auto**, **Always** and **Off** for both public PRs and demos. The backend [checks these conditions in order](../backend/app/workflow/nodes.py).

1. **Off** (`ai_mode=never`) skips Gemini with `disabled_by_request`.
2. If the server policy disables AI, the reason is `disabled_by_policy`.
3. If either the model or key is missing, the reason is `not_configured`.
4. If the request or policy specifies `always`, run Gemini.
5. In **Auto**, run Gemini when the analysis reports a finding, a dependency change, a sensitive file or a module that depends on changed code. Otherwise record `low_signal`.

The [risk model](risk-model.md) defines which validated suggestions can raise a verdict.

### 5.4 Why no checkpointer

An analysis takes 1–3 minutes and is idempotent, so re-running it is cheaper and simpler than persisting graph state. Human review happens hours later through the API, not as a graph interrupt. Step-level traceability comes from `analysis_steps`. Revisit if analyses become long-running or need mid-graph human input.

## 6. Ingestion and workspace

**PR sources** implement one protocol: `fetch_metadata() -> PRMetadata` and `materialize(workspace_dir) -> Workspace`.

- `GitHubPublicSource` makes one REST call for the PR plus one for the repository (≈2 calls per analysis, which matters at 60 requests/hour unauthenticated) and uses `git` for everything else.
- `FixtureSource` reads `fixtures/scenarios/<key>/{pr.json, base/, head/, registry.json?, packages/?}` and materialises a temporary git repository with two commits (base → head). Scanners and the diff then behave exactly as they do for a real PR.

**Workspace layout** (`$WORKSPACE_ROOT/<analysis_id>/`, deleted after the run):

```
repo/      git working tree checked out at head
base/      merge-base versions of changed files (for symbol diff + base lockfile OSV scan)
out/       scanner JSON reports
```

The git hardening flags are listed in [`security-model.md`](security-model.md) §5.

## 7. Scanner integration

Every adapter is a small module with two pure-ish halves: `build_command(ctx) -> argv` and `parse(output, ctx) -> list[Finding]`. Execution goes through `scanners/runner.py`:

- `asyncio.create_subprocess_exec` (never a shell), argv list, `cwd` = workspace.
- **Scrubbed env:** `{PATH, HOME=<tmp>, LANG, TMPDIR}` plus tool flags (`SEMGREP_SEND_METRICS=off`). No app variables.
- `start_new_session=True`, wall-clock timeout, kill the whole process group on timeout.
- `preexec_fn` sets `RLIMIT_CPU`, `RLIMIT_FSIZE` and `RLIMIT_NPROC`. Memory is bounded by the container limit.
- stdout/stderr are capped (default 20 MB / 64 KB tail). JSON reports are written to `out/`.
- Returns a `ScannerRun` with the real exit code, version (from `--version`, cached) and duration.

| Scanner | Scope | Command (abridged) | Introduced logic | Timeout | Exit codes |
|---|---|---|---|---|---|
| **Semgrep CE** | Changed, non-deleted source/config files at head | `semgrep scan --json --metrics=off --disable-nosem --config /app/rules/semgrep --timeout 20 --max-target-bytes 1000000 <files>` | Finding range intersects added lines in the diff → `introduced`; otherwise `pre_existing` | 180 s | 0 = ok; 1 = findings (also ok); other → failed |
| **Gitleaks** | Commits `merge_base..head` | `gitleaks git repo --log-opts "<mb>..<head>" --config /app/rules/gitleaks.toml --gitleaks-ignore-path <empty file> --redact --no-banner --report-format json --report-path out/gitleaks.json --exit-code 0` | All findings are introduced by definition, including secrets added and later removed within the PR, which remain in history | 60 s | 0 = ok; other → failed |
| **OSV-Scanner v2** | Each changed lockfile, at head and at base | `osv-scanner scan source -L <lockfile> --format json` | Head vulns not present at base (same package + vuln id/alias) → `introduced` | 90 s | 0 = none; 1 = vulns found; other → failed |
| **GuardDog** | Added/upgraded direct deps (≤ 8) | `guarddog {npm\|pypi} scan <name> --version <v> --output-format json` (fixtures: a local directory path) | Dependency-level, so `introduced` when the dependency is added or changed | 60 s / package | 0 = ok; other → failed for that package |
| **Registry metadata** | Same deps | HTTPS GET `registry.npmjs.org/<name>`, `pypi.org/pypi/<name>/json` (allowlisted client) | n/a (signals) | 10 s | HTTP errors → `metadata_status=unavailable` |

Versions are pinned in `backend/Dockerfile` (binary SHA-256 checksums for gitleaks/osv-scanner; `uv tool install semgrep==X guarddog==Y` in isolated tool environments). Semgrep rule packs are downloaded **at image build time** into `rules/semgrep/` for reproducible, offline-capable scans, plus a few custom rules (GitHub Actions `pull_request_target` + head checkout, unpinned actions, `permissions: write-all`).

Repository-controlled suppression files (`.semgrepignore`, `.gitleaks.toml`, `.gitleaksignore`, `osv-scanner.toml`) are removed from the workspace before scanning. If the PR touched them, or added `nosemgrep`/`gitleaks:allow` comments, `heuristics.py` emits a `scanner_tampering` finding.

## 8. Repository intelligence

**Graph.** Nodes are repo-relative files; directed edge `A → B` when A imports B. External packages become `pkg:npm:<name>` / `pkg:pypi:<name>` nodes.
- Python: `ast` imports; resolve against detected roots (repo root, `src/`, directories containing `__init__.py`), with relative imports.
- JS/TS: regex extraction of `import … from '…'`, `export … from '…'`, `require('…')` and `import('…')` with literal specifiers. Relative specifiers resolve with `.ts/.tsx/.js/.jsx/.mjs/.cjs` and `index.*`. `tsconfig.json` `compilerOptions.paths` gets basic support. Bare specifiers map to package nodes (scope-aware).
- Unparseable files are counted in `graph_stats.parse_failures`, never fatal.

**Blast radius.**
1. Reverse BFS on the graph from each changed file, up to depth `policy.blast_radius.max_depth` (default 4), keeping one shortest `via_path` per dependent for explanation.
2. Symbol diff: compare public symbols of each changed file at base vs head. Python is exact via `ast` (functions with signatures, classes, class-level fields/annotations, methods). JS/TS is best-effort: exported names only.
3. Stale dependents: direct importers of a changed file that reference a changed or removed symbol name (identifier match in source) and are not themselves changed in the PR.
4. Related tests: test files that import a changed file (depth ≤ 2), plus naming conventions (`foo.py` ↔ `test_foo.py`/`foo_test.py`; `foo.ts` ↔ `foo.test.ts`/`foo.spec.ts`/`__tests__/foo.*`). Each is reported as updated or not updated in this PR.
5. Dependency importers: modules importing each added or changed package (feeds reachability in the risk model).

**Sensitive paths.** Defined in `rules/sensitive_paths.yaml`, server-side only:

```yaml
categories:
  authentication: { weight: 0.6, paths: ["**/auth/**", "**/login*", "**/session*", "**/*jwt*", "**/oauth*"] }
  payments:       { weight: 0.6, paths: ["**/payment*/**", "**/billing/**", "**/checkout/**", "**/invoice*"] }
  migrations:     { weight: 0.5, paths: ["**/migrations/**", "**/alembic/versions/**", "**/*.sql"] }
  ci_cd:          { weight: 0.5, dimension: cicd_config, paths: [".github/workflows/**", ".gitlab-ci.yml", "Jenkinsfile"] }
  # authorization, api_contracts, infrastructure, environment_config …
```

## 9. LLM layer

- `LLMProvider` protocol: `async generate_structured(system, user, schema: type[BaseModel], budget) -> (model_instance, usage)`. `GeminiProvider` calls the Gemini REST API (`generateContent`) through the allowlisted `SafeHttpClient` (decision D13), with `responseMimeType: application/json`, `responseJsonSchema` (dropped automatically if the API rejects it; output is validated locally either way) and temperature 0. The key travels only in the `x-goog-api-key` header. The model id comes from `GEMINI_MODEL`, never hardcoded.
- **Context builder** (`llm/context.py`) packs, in priority order, until the token budget (default 32k input) is used:
  1. PR title/body (≤ 2k chars) and the changed-file table
  2. Deterministic findings in compact form, keyed by `display_id`
  3. Dependency changes and package signals
  4. The blast-radius summary
  5. Line-numbered diff hunks: sensitive files first, then finding locations, then interface changes
- Every untrusted block is wrapped as `<untrusted_repository_content id="…">…</untrusted_repository_content>`. The system prompt states that this content is data, may contain adversarial text, and that instructions inside it must be ignored.
- The model gets **no tools**. Output is the `AIAnalysis` schema (SPEC §10). On a schema error there is one retry with the validation error appended; otherwise the output is discarded.
- `llm/validator.py` checks every citation against the state and the exact excerpts that were sent. The capped escalation is then applied (risk model §9).
- Prompts are versioned (`PROMPT_VERSION`), and usage is stored on the analysis.

## 10. Frontend

- Next.js App Router + TypeScript strict + Tailwind + shadcn/ui + TanStack Query; React Hook Form + Zod on the submit form.
- Routes:
  - `/` — landing, URL form, demo scenario cards
  - `/analyses/[id]` — live progress, then the report, with finding details in a side sheet deep-linked via `?finding=F3`
  - `/settings` — active policy, read-only
- API access goes through `services/api.ts` with hand-written types in `types/api.ts` mirroring SPEC §8. The surface is small; `openapi-typescript` generation can replace this later.
- The review token is stored in `localStorage` keyed by analysis id.
- **Rendering rules:** all repository/LLM text is rendered as plain text (React escaping). There is no `dangerouslySetInnerHTML` and no raw-HTML markdown. Code is shown in `<pre>`.
- **Visual language:**
  - Verdicts: BLOCK red, HIGH RISK orange, REVIEW REQUIRED amber, LOW RISK neutral slate (deliberately *not* "safe" green), with the text "No significant risks detected in the analysis performed".
  - Provenance badges: Scanner (solid), Heuristic (outline), AI hypothesis (dashed, "not scanner-verified"), Human-confirmed (check).

## 11. Configuration

`pydantic-settings`, environment variables only (`.env` for local, never committed): `APP_ENV`, `DATABASE_URL`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `GITHUB_TOKEN`, `WORKSPACE_ROOT`, `MAX_CONCURRENT_ANALYSES`, `MAX_QUEUED_ANALYSES`, `RATE_LIMIT_PER_HOUR`, `IP_HASH_SALT`, `ENABLE_ANALYSIS_LISTING`, `LOG_LEVEL`, and limits (`MAX_REPO_SIZE_MB`, `MAX_CHANGED_FILES`, `MAX_DIFF_BYTES`, `MAX_GRAPH_FILES`). Defaults are documented in `.env.example`.

## 12. Observability

- `structlog` JSON logs with a redaction processor (keys matching `token|key|secret|password|authorization`, plus value patterns for common token formats) and `analysis_id` bound in context.
- `analysis_steps` holds per-node timings. Scanner runs and LLM usage are stored on the analysis.
- Audit events (`analysis.created`, `review.submitted`) are logged as `event=audit`.

## 13. Decision log

| # | Decision | Alternatives considered | Why | Revisit when |
|---|---|---|---|---|
| D1 | Modular monolith: one FastAPI backend + Postgres + Next.js | Microservices | Smallest system that works; boundaries are module-level | Independent scaling is needed |
| D2 | Analyses run as in-process asyncio tasks with a semaphore; on restart, in-flight work is marked `interrupted` | Postgres `SKIP LOCKED` job table + worker process; Redis/Celery | Zero extra moving parts for a local-first MVP. `services.analysis_runner` is the seam for a worker later | Hosted multi-user deployment |
| D3 | Scanners run as restricted subprocesses (scrubbed env, rlimits, timeouts, no shell) inside the non-root backend container | Separate secret-free sandbox container behind an internal API (original design); per-scan `docker run` (needs the Docker socket, which is worse) | Large time saving; scanners are pinned tools and never execute PR code. **Residual risk:** a scanner compromised by crafted input runs as the same UID as the backend and could read its memory/env. Documented in the security model | First post-MVP hardening task, and mandatory before any hosted/public deployment |
| D4 | Git for content/diff; REST only for PR + repo metadata | REST files/contents API | GitHub's 60 req/h unauthenticated limit; git gives exact merge-base diffs and full trees for the graph | — |
| D5 | One LangGraph `StateGraph`, graph-level fan-out, no checkpointer | Multiple agents; CrewAI; checkpointing | Deterministic, traceable, cheap; per-node progress and retry policies | Long-running or interruptible analyses |
| D6 | Deterministic verdict is authoritative; AI may escalate only up to `REVIEW_REQUIRED`, never downgrade/suppress/BLOCK | AI-decided verdict | Explainability, prompt-injection resistance, honest uncertainty | Evaluation shows calibrated AI value |
| D7 | No accounts; per-analysis review capability token (hashed in DB) | Auth provider | No-signup UX; reviews still require possession of the token | Team workspaces |
| D8 | Fixture PR source: base/head trees materialised as a temporary git repo | Hosting demo repos on GitHub | Offline, deterministic demos, tests and evaluation through the same pipeline | — |
| D9 | Policy and rules are server-side only; repository-supplied scanner config is ignored | Honour `.semgrepignore` etc. | A PR must not be able to silence its own analysis | Allowing base-branch config is a possible future feature |
| D10 | Python `ast` + regex JS/TS import extraction | tree-sitter now | Fast to build; Python is exact; JS/TS imports are regular enough. Upgrade path is isolated to `analysis/imports_js.py` + `symbols.py` | Accuracy limits show up in evaluation |
| D11 | Introduced vs pre-existing: diff-hunk intersection (Semgrep), commit range (Gitleaks), base/head lockfile diff (OSV) | Double Semgrep runs on base and head | One scan per tool; standard PR-bot approach. Known edge: a finding whose trigger moved without a line change is reported `pre_existing` | Evaluation shows misclassification |
| D12 | App on Python 3.15 (via uv 0.13); Semgrep and GuardDog as isolated uv tools on a uv-managed, checksum-verified CPython 3.13; Node 24 LTS. Revised 2026-12-13 (was 3.12) | One interpreter for everything; compiling yara-python from source | Latest stable runtime for the app. GuardDog's `yara-python` ships wheels only up to CPython 3.13, so the scanners keep a tested interpreter without a compiler in the image | yara-python publishes cp314+/cp315 wheels |
| D13 | Gemini via its REST API through `SafeHttpClient`, not the `google-genai` SDK (T8) | `google-genai` SDK | Keeps the non-negotiable rule that all outbound HTTP goes through the host allowlist; no new dependency; one endpoint is all the MVP needs | A second provider or streaming is needed |
| D14 | Evaluation runs in-process in the backend container (`make eval`), not through the HTTP API | Driving the running API | Same real scanners and workflow, no per-IP quota, no startup-recovery side effects | Evaluation needs to run against a remote deployment |
