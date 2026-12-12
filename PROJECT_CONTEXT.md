# PROJECT_CONTEXT.md

> A concise hand-off file for switching between Claude Code, Cursor and other agents. Keep it current: update it at the end of every task.

**Last updated:** 2026-12-12 — T1–T4 complete (ingestion, Slice 1 pipeline, thin UI)
**Milestone:** working, demonstrable MVP by **Wednesday 2026-12-16**

## Vision

PR Sentinel is a pre-merge risk intelligence platform. It correlates security scanner output with repository context (diff, dependency changes, import-graph blast radius, sensitive paths, test coverage) in a deterministic, explainable risk engine. Gemini adds evidence-validated contextual reasoning. It complements existing scanners and never replaces them. The LLM never decides; `LOW_RISK` never means "secure".

## Architecture (one screen)

- **Services:** `frontend` (Next.js 16) → `backend` (FastAPI + in-process LangGraph workflow + scanner subprocesses) → `db` (PostgreSQL 16 on host port **5433**). Run with Docker Compose.
- **Workflow (planned):**
  1. `ingest_pr`, `prepare_workspace`, `analyze_diff`
  2. In parallel: semgrep, gitleaks, dependency diff → (osv, guarddog, registry metadata), and import graph → blast radius
  3. `correlate`, then `score` (gates and floors)
  4. Optionally Gemini, then evidence validation
  5. `report`
- **Sources:** public GitHub PRs (REST metadata + hardened git), or synthetic fixtures in `fixtures/scenarios/`, which materialise as a temporary git repo.
- **Data:** 4 tables: `analyses` (with JSONB report sections), `analysis_steps`, `findings`, `review_decisions`. Every enum column has a DB check constraint.
- **Policy:** `backend/app/rules/policy.yaml` (from T3), hashed and snapshotted per analysis.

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
| D12 | Python 3.12 / Node 24 |

## Completed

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
- **Verified (real runs, 2026-12-12):**
  - `make lint` ✅
  - backend 104 tests passed, incl. DB and API end-to-end with a stubbed Gitleaks binary; frontend 27 passed
  - `make test-scanners` ✅ (real Gitleaks finds the synthetic AWS key; value redacted)
  - `make demo-secret` → BLOCK with 2 redacted findings
  - Real PR pallets/markupsafe#538 via the UI → REVIEW_REQUIRED (coverage low: honest, since most scanners are not built yet)
  - Browser check of both flows

## Current status

Slice 1 works end to end: `make up` → http://localhost:3000. Submitting a public PR or running the leaked-secret demo goes through the real pipeline. Only Gitleaks runs today, so every real PR comes back at least REVIEW_REQUIRED (coverage rule) until T5/T6 land.

## Known issues / notes

- Compose sets `FORWARDED_ALLOW_IPS="*"` so the per-IP quota sees the browser's IP through the Next.js proxy. This is safe only because port 8000 binds to 127.0.0.1. Revisit before hosting.
- Gitleaks' generic-api-key rule also fires on the synthetic AWS *secret* key, reported as medium/low confidence (F2 in the demo). Fine for now; correlation in T7 may merge them.
- The demo score shows 10/100 with band LOW while the verdict is BLOCK. This is by design: the gate decides, not the score. T9 should explain it visually.
- The T4 agent installed shadcn `separator` and `collapsible`, which are unused. Remove them or use them in T9.

- `frontend/AGENTS.md` is generated by Next.js 16 and re-added by `next dev`. It says to read `node_modules/next/dist/docs/` before writing Next.js code (this version has breaking changes). Keep it.
- `frontend/next.config.ts` has scaffold defaults `cacheComponents` and `partialPrefetching` enabled. Builds fine; revisit if they interfere with dynamic report pages.
- shadcn's `cn` helper comes from the npm package `cn`. Registry metadata checked: maintainer `shadcn`, repository `shadcn-ui/cn`, no install scripts, no dependencies. Fine.
- The backend image includes dev dependencies (pytest etc.) so `make test-scanners` can run in it. Acceptable for the local MVP; split the build targets before hosting.
- The backend container root filesystem is writable (not `read_only`) because Semgrep and GuardDog write caches under `$HOME`/tmp. Revisit with the sandbox split.
- Residual risk from D3 (scanner and backend share a UID). Acceptable for local use only.
- Unauthenticated GitHub API allows 60 requests/hour; set `GITHUB_TOKEN` in `.env` if testing many real PRs.

## Pending (see TODO.md for the live list)

T5 scanners → T6 repository intelligence → T7 risk engine + demo fixtures → T8 Gemini → T9 report UI + review → T10 evaluation → T11 README + CI.

## Current limitations (product, by design for MVP)

- Public GitHub repositories only.
- Python/JS/TS graph analysis only.
- npm + PyPI dependency intelligence only.
- Import-level (not call-graph) reachability.
- Tests are never executed.
- No accounts.
- Local deployment only.
