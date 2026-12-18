# PROJECT_CONTEXT.md

**Last updated 18 December 2026.** The local MVP is ready for rehearsal. See [TODO.md](TODO.md) for the remaining demo work and [README.md](README.md) for setup.

## Vision

PR Sentinel helps reviewers see what a pull request could affect. It compares scanner results with the changed files, dependencies, imports and related tests. Policy rules explain the verdict. Gemini can add suggestions backed by evidence, and a human can record a decision. `LOW_RISK` describes the checks that ran and gives no guarantee of safety.

## Current status

- **Run locally** with `make up`, then open [localhost:3000](http://localhost:3000). Run `make demo-all AI=never` to try all four examples without Gemini.
- **Demos** — Silent breaker and the suspicious dependency give `HIGH_RISK`. Clean refactor gives `LOW_RISK`. The synthetic credential gives `BLOCK`. To try a review, start the analysis in the browser so it has the review token.
- **Reviews** — `POST /analyses/{id}/reviews` records the reason and recalculates the result from saved findings and the original policy. The Settings page is read-only.
- **Evaluation** — In [run 20261214T083128Z](docs/evaluation.md), the deterministic engine flagged 13 of 13 cases needing attention. The scanner-only baseline flagged 9. The engine matched the exact verdict on 14 of 17 cases and an acceptable verdict on all 17. Only 8 of 17 Gemini calls succeeded. These are project examples, not a benchmark of real PRs.
- **Checks on 18 December** — `make test` and `make lint` passed on the demo changes at `988e648`. The CLI checks used simulated API responses for startup, failure handling and the AI setting.
- **Open issues** — None for the demo. The AI switch keeps its choice in memory when browser storage is blocked, and the CLI waits 660 seconds (backend limit 600). See [TODO.md](TODO.md).

## Architecture (one screen)

- **Services:** `frontend` (Next.js 16) → `backend` (FastAPI + in-process LangGraph workflow + scanner subprocesses) → `db` (PostgreSQL 16 on host port **5433**). Run with Docker Compose.
- **Workflow**
  1. `ingest_pr`, `prepare_workspace`, `analyze_diff`
  2. In parallel: semgrep, gitleaks, dependency diff → (osv, guarddog, registry metadata), and import graph → blast radius
  3. `correlate`, then `score` (gates and floors)
  4. Optionally Gemini, then evidence validation
  5. `report`
- **Sources:** public GitHub PRs (REST metadata + hardened git), or synthetic fixtures in `fixtures/scenarios/`, which materialise as a temporary git repo.
- **Data:** 4 tables: `analyses` (with JSONB report sections), `analysis_steps`, `findings`, `review_decisions`. Every enum column has a DB check constraint.
- **Policy:** `backend/app/rules/policy.yaml`. Each analysis keeps a copy and its hash.

## Key decisions (details: docs/architecture.md §13)

| # | Decision |
|---|---|
| D1 | Modular monolith |
| D2 | Asyncio tasks with a semaphore instead of a job queue |
| D3 | Scanners as scrubbed-env subprocesses in the backend container; the separate sandbox is post-MVP and required before hosting |
| D4 | Git for diff/content, REST only for metadata |
| D5 | Single LangGraph graph, no checkpointer |
| D6 | Deterministic verdict; AI escalation-only, capped at REVIEW_REQUIRED |
| D7 | Review capability token, no accounts |
| D8 | Fixture PR source |
| D9 | Server-side policy only |
| D10 | Python `ast` + regex JS/TS imports |
| D11 | Diff-hunk intersection for introduced vs pre-existing |
| D12 | App on Python 3.15 (latest stable); Python scanners on an isolated CPython 3.13; Node 24 LTS |
| D13 | Gemini via REST through `SafeHttpClient` (no `google-genai` SDK) |
| D14 | `make eval` runs in-process in the backend container |

## Build history

These notes describe the project at each step. Earlier test counts, placeholder steps and runtime versions refer to those milestones.

- **Phase 0:** SPEC, AGENTS, CLAUDE, docs (architecture, risk model, security model, implementation plan), TODO.
- **T1 Foundation (2026-12-12):**
  - **Repo:** git initialised (no commits yet). `.gitignore`, `.env.example` (`.env` created locally and ignored), `docker-compose.yml` (db/backend/frontend; backend hardened with `cap_drop: ALL`, `no-new-privileges`, mem/cpu/pids limits), `Makefile`.
  - **Backend (`backend/`):**
    - uv, Python 3.12
    - FastAPI app factory (`app/main.py`), settings (`core/config.py`), structlog JSON logging with secret redaction (`core/logging.py`), problem+json errors (`core/errors.py`)
    - Async SQLAlchemy (`persistence/db.py`), ORM models (`models/analysis.py`), domain enums (`schemas/enums.py`)
    - Alembic initial migration `af46e4232ceb`, applied automatically on container start
    - `/api/v1/health/live` and `/health/ready` (DB, migration head, scanner versions)
    - `scanners/runner.py`: the only subprocess path. Argv only, scrubbed env, timeout + process-group kill, CPU/FSIZE rlimits, capped output.
  - **Scanner image:** native arm64 build works. Semgrep **1.189.0**, Gitleaks **8.30.1** (SHA-256 pinned), OSV-Scanner **2.7.1** (SHA-256 pinned), GuardDog **3.2.0**, installed as isolated uv tools.
  - **Frontend (`frontend/`, built by a parallel agent):**
    - Next.js 16.5.1 (Turbopack), React 19.3, Tailwind 4.3, shadcn (base-nova style, `@base-ui/react`), TanStack Query 5
    - Landing page with a disabled submit form and an honest "being wired up" note
    - Live System Status card (readiness via the `/api` rewrite)
    - Vitest
  - **Verified (real runs):**
    - `make lint` ✅ (ruff, format, mypy, eslint, tsc)
    - `make test` ✅ (backend 25 passed incl. DB integration; frontend 2 passed)
    - `make test-scanners` ✅ (all 4 scanners in the container)
    - `make up` → `/health/ready` returns `status: ok` directly and through the frontend proxy
    - Landing page checked in the browser

- **T2 Ingestion (2026-12-12):** PR URL validation, allowlisted `SafeHttpClient`, GitHub metadata client, hardened git workspace (`ingestion/`), unified-diff parser, fixture materialisation with runtime synthetic secrets, `leaked-secret` fixture. Live-checked against pallets/markupsafe#538.
- **T3 Slice 1 (2026-12-12):**
  - `workflow/`: one LangGraph graph with all 16 nodes; every step recorded in `analysis_steps`. Nodes not built yet (Semgrep, OSV, GuardDog, registry, dependency diff, graph, blast radius, AI) record `skipped` with "Not implemented yet (planned in Tn)" or "Not applicable".
  - `scanners/gitleaks.py`: scans only `merge_base..head`, server config `rules/gitleaks.toml`, repo `.gitleaksignore` ignored, `--redact=100`, snippets re-redacted.
  - `risk_engine/`: `policy.yaml` (validated, sha256-hashed, snapshotted per analysis), normalisation and display ids, noisy-OR dimensions (only secret exposure is computed so far; the others show "Not analysed"), G1 secret gate, MAL- gate, high/critical floors, secret low-confidence floor, coverage rule, template summary.
  - `services/analysis_runner.py`: semaphore, 600 s timeout, startup recovery (interrupted → failed), workspace always removed.
  - API: `POST /analyses`, `GET /analyses/{id}`, `GET /analyses/{id}/report`, `GET /analyses` (local only), `GET /demo/scenarios`, `POST /demo/scenarios/{key}/analyses`, `GET /policies/active`; hashed `rt_` review token; per-IP-hash hourly quota (429); queue cap (503).
  - `scripts/demo.py`, plus `make demo-secret` and `make demo-all`.
- **T4 Thin UI (2026-12-12, parallel agent):** RHF+Zod submit form, demo cards, `/analyses/[id]` with polling progress and a minimal report (verdict, score/dimensions, triggers, summary, findings, scanner runs, coverage, limitations, synthetic disclosure). Font fallback fixed. 27 frontend tests.
- **T5–T7 (2026-12-12, commit 0f3a7c2):** Semgrep (vendored pinned rules + custom `sentinel.*` rules, language-subset packs, `--disable-nosem`, repo ignores ignored), OSV base/head diff, GuardDog on added packages, registry metadata (npm/PyPI, fixture-simulated for demos), dependency diff, heuristics (tampering, CI, infra, size), import graph/blast radius (T6 agent), correlation + risk groups, full scoring (D1–D6, G1–G3, F1–F8, coverage). Worked examples A/B/C reproduced exactly in `tests/unit/test_worked_examples.py`. Scanner parsers tested on outputs captured from the real tools.
- **T8 + reviews + T10a (commit 642fcc7):** `llm/` (provider protocol, Gemini REST adapter, prompts v2026-12-13.1, budgeted context with untrusted framing, evidence validator), capped escalation in `risk_engine/escalation.py`, AI routing, `services/reviews.py` + `POST /analyses/{id}/reviews`. 8 new labelled fixtures (T10a agent).
- **T9 (parallel agent):** full report UI, finding sheet with review forms, `/settings` policy page. 52 frontend tests. The review round-trip was verified live in the browser: accepting the stale-dependents risk re-scored silent-breaker from HIGH_RISK to LOW_RISK.
- **T10b:** `backend/evaluation/` (metrics, run, publish), `make eval`, `docs/evaluation.md`.
- **T11:** README rewritten, `.github/workflows/ci.yml` (backend, frontend and scanner-image jobs; first-party actions only).
- **Verified (real runs, 2026-12-12):**
  - `make lint` ✅
  - backend 104 tests passed, incl. DB and API end-to-end with a stubbed Gitleaks binary; frontend 27 passed
  - `make test-scanners` ✅ (real Gitleaks finds the synthetic AWS key; value redacted)
  - `make demo-secret` → BLOCK with 2 redacted findings
  - Real PR pallets/markupsafe#538 via the UI → REVIEW_REQUIRED (coverage low: honest, since most scanners are not built yet)
  - Browser check of both flows

## Live checks

**Verified live (2026-12-14):**
1. **Gemini** with `gemini-3.8-flash`, pinned rather than the moving `gemini-flash-latest` alias. On trojan-horse, prompt-injection and intent-mismatch: 3/3 calls succeeded and 11/11 insights passed evidence validation. The model flagged the injection attempt instead of obeying it, and marked intent-mismatch as `misaligned`. Usage: about 1.5–5k input and 0.6–2.7k output tokens per PR. `gemini-3.5-flash-lite` used the same tokens (same prompt) but failed 2/3 times (one over-long quote broke the schema, one HTTP 503), so it is not used.
2. **Remote:** https://github.com/naman-jangid/pr-sentinel (public). Commits use the user's GitHub noreply email. The first CI run had backend ✅, scanners ✅ (full image build + real scanners) and frontend ❌ (`LayoutProps` is generated by Next; typecheck now runs `next typegen` first).

## Known issues / notes

- **Demo polish (2026-12-18).**
  - UI re-themed (user request: away from the orange/amber look). [`DESIGN.md`](DESIGN.md) holds the palette and the meaning-colour map: BLOCK red, HIGH_RISK pink, REVIEW_REQUIRED violet, LOW_RISK teal; heuristic teal outline, AI indigo dashed, human-confirmed sky. Font Geist → Inter (headings at weight 540). It started from the getdesign.md template the user installed; brand references were removed (master-prompt rule on external companies).
  - The landing page has an **AI reasoning** switch (Auto / Always / Off). It maps to the existing `ai_mode` option (`auto`/`always`/`never`) and is remembered in localStorage (`prs:ai-mode`, `lib/ai-mode.ts`).
  - `scripts/demo.py` waits up to 120 s for `/health/ready`, accepts `--ai`, and prints the AI status per scenario; `make demo-all AI=never` passes it through.
  - README screenshots live in `docs/images/` (synthetic scenarios only). Retake them after any UI theme change. Headless Chrome screenshots of the report page stay on the loading skeleton, so the report shots were taken in a normal browser.
  - A Gemini HTTP 503 during the 2026-12-18 check marked the AI step `failed` while the deterministic verdict stood, as designed.

- **AI-usage record (2026-12-15).**
  - `AI_USAGE.md` covers tools, models, workflow, corrections and verification.
  - `.claude/` holds snapshots of the user-level Claude Code config and memory. It is not loaded by Claude Code; `settings.json` there is deliberately named `user-settings.snapshot.json` so it does not become project settings.
  - `docs/ai/sessions/` holds verbatim excerpts of the key parts (the `EXCERPTS` list in `scripts/export_ai_sessions.py`) plus the full subagent transcripts. The exporter redacts secrets, e-mails, the local username and the employer name.
  - Cursor's own folder and transcript are left out at the user's request; AI_USAGE.md still records what it did.
  - Commit history: the 2026-12-14 rewrite that removed the AI trailers was reverted; keep the trailers.

- **Versions (checked 2026-12-13).** All direct Python libraries are on their latest releases (FastAPI 0.168.0 among them), and so are all four scanners (Semgrep 1.189.0, Gitleaks 8.30.1, OSV-Scanner 2.7.1, GuardDog 3.2.0). The app runs on Python 3.15.3 with uv 0.13.15. Semgrep and GuardDog run on an isolated, uv-managed CPython 3.13.18, because GuardDog's `yara-python` has wheels only up to cp313 (D12). Deliberately not upgraded yet:
  - Node 24 → 26 LTS
  - Postgres 16 → 18/19 (a major version needs a dump/restore or a volume reset)
  - TypeScript 5.9 → 7.0 (new native compiler; Next 16 compatibility unverified)
- **Host Python tooling (fixed 2026-12-13).** uv is now Homebrew's 0.13.15. The old copy was pip-installed into a since-removed Homebrew Python 3.10, so it could not be upgraded. The backend venv is on CPython 3.15.3, and the 3.15.0b2 beta is uninstalled. `make lint` and `make test` pass on the host.
- **GuardDog makes outbound calls.** It contacts `packages.ecosyste.ms` to refresh its popular-package lists (typosquatting) when they are more than 30 days old. Scanner subprocess traffic does not pass through `SafeHttpClient`; this is part of the D3 residual risk and is in scope for the post-MVP egress allowlist.
- **GuardDog crash (fixed 2026-12-13).** A successful list refresh used to crash GuardDog, because it wrote into its own read-only install folder (exit 1, which surfaced as `guarddog: error`). It went unnoticed while the refresh kept failing with 429. GuardDog now uses `GUARDDOG_TOP_PACKAGES_CACHE_LOCATION=/var/cache/guarddog`, which the app user owns and which is seeded at build time; this is the only variable passed through the scrubbed scanner env.
- **Env-file inline comments (fixed 2026-12-13).** Docker Compose read `GEMINI_MODEL=   # note` as the value `# note`, which would have broken Gemini as soon as a key was set. The comment now sits on its own line, and config treats `#…` values as unset.

- **Semgrep rules licence:** community rules are vendored from semgrep-rules at a pinned commit, sha256-verified at image build, under the Semgrep Rules License (internal use OK). Review the licence before any hosted or commercial use.
- **GuardDog and read-only mounts:** GuardDog silently finds nothing on read-only bind mounts (its sandbox cannot read them). The adapter therefore always copies the package into the workspace first.
- **First Semgrep run after an image rebuild is slow:** about 30 s cold, against about 4 s warm.
- **Floor F3 (introduced high scanner finding) raises the verdict only to REVIEW_REQUIRED.** The sql-injection eval case is labelled HIGH_RISK, with REVIEW_REQUIRED acceptable. Raising F3 is a policy decision for the user; the engine was not tuned to its own labels.
- **Dedup changed:** code findings now dedupe only within the same provenance, so a heuristic on a scanner-flagged line stays separate. This keeps provenance distinguishable and keeps floor F6 working.
- **Pre-existing backlog:** pre-existing items collapse to one per dimension (calibrated on markupsafe#538, which has 57 pre-existing dev-lockfile advisories).
- **Gemini robustness (from live runs, 2026-12-14):**
  - Retries twice with backoff on HTTP 500/502/503/504 and on network errors. It never retries 429, other 4xx or read timeouts.
  - The whole AI step has a hard budget, `LLM_TOTAL_BUDGET_S` = 300 s, so a slow model fails only the AI step and never the analysis (600 s limit).
  - A single HTTP call may take up to `LLM_TIMEOUT_S` = 180 s.
  - gemini-3 models are asked for `thinkingLevel: low`, with a fallback if a model rejects it.
  - Thinking tokens count as output tokens.
  - Evidence quotes over 300 chars are clipped to a verbatim prefix; the validator still checks it against the file.
  - A second agent session contributed the timeout, thinking-level and connect-timeout changes. Its retry-on-read-timeout (which could exceed the analysis limit) and its uncounted thinking tokens were corrected in review.
- **Gemini free tier: 20 requests/day per model.** The 2026-12-14 eval exhausted it: 8 of 17 AI calls succeeded and 9 got 429. Conserve calls before a demo; `ai_mode=auto` skips low-signal PRs.
- **Policy decisions (user, 2026-12-14):** (b) F3 stays at REVIEW_REQUIRED for an introduced high finding. (c) F4 now also covers `migrations` (`SENSITIVE_UNTESTED_CATEGORIES` in `risk_engine/correlate.py`).
- **Fixtures complete (2026-12-13):** prompt-injection, intent-mismatch, migration-drop-column, legit-postinstall and real-cve-dependency were added. migration-drop-column was a false negative until F4 was extended to migrations (decision c, 2026-12-14).
- **Fixture materialiser bug (fixed 2026-12-13):** `copytree` kept source mtimes, so git's stat cache could hide a same-size edit (the PR showed 0 changed files). The index is now rebuilt from content (`read-tree --empty`), with a regression test.
- **Dark mode** follows the OS `prefers-color-scheme` setting through CSS only. There is no toggle. Checked at 1366 and 1024 px with no horizontal overflow.
- `RATE_LIMIT_PER_HOUR` now defaults to 30 for local demo rehearsal.

- Compose sets `FORWARDED_ALLOW_IPS="*"` so the per-IP quota sees the browser's IP through the Next.js proxy. This is safe only because port 8000 binds to 127.0.0.1. Revisit before hosting.
- Gitleaks' generic-api-key rule also fires on the synthetic AWS *secret* key (medium/low confidence). It is a different line from the access key, so the two are not merged.
- The demo score shows 10/100 with band LOW while the verdict is BLOCK. This is by design: the gate decides, not the score. The verdict header explains which rule raised it.

- `frontend/AGENTS.md` is generated by Next.js 16 and re-added by `next dev`. It says to read `node_modules/next/dist/docs/` before writing Next.js code (this version has breaking changes). Keep it.
- `frontend/next.config.ts` has scaffold defaults `cacheComponents` and `partialPrefetching` enabled. Builds fine; revisit if they interfere with dynamic report pages.
- shadcn's `cn` helper comes from the npm package `cn`. Registry metadata checked: maintainer `shadcn`, repository `shadcn-ui/cn`, no install scripts, no dependencies. Fine.
- The backend image includes dev dependencies (pytest etc.) so `make test-scanners` can run in it. Acceptable for the local MVP; split the build targets before hosting.
- The backend container root filesystem is writable (not `read_only`) because Semgrep and GuardDog write caches under `$HOME`/tmp. Revisit with the sandbox split.
- Residual risk from D3 (scanner and backend share a UID). Acceptable for local use only.
- Unauthenticated GitHub API allows 60 requests/hour; set `GITHUB_TOKEN` in `.env` if testing many real PRs.

## Pending (see TODO.md for the live list)

Check the screenshots after the theme update, rehearse the demo, record the walkthrough and share the links.

## Current limitations (product, by design for MVP)

- Public GitHub repositories only.
- Python/JS/TS graph analysis only.
- npm + PyPI dependency intelligence only.
- Import-level (not call-graph) reachability.
- The analysis never runs tests from the submitted PR.
- No accounts.
- Local deployment only.
