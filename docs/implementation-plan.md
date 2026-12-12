# PR Sentinel — Implementation Plan

Milestone: **working, demonstrable MVP by Wednesday 2026-12-16**. The developer has limited, part-time availability each day, so the plan optimises for:

- small tasks that can each be tested on their own
- a project that is **runnable and demoable after every task**
- few approval points

The live checklist is in [`TODO.md`](../TODO.md); this document explains each task.

## 1. Priorities (by demo impact)

| Priority | Outcome | Why |
|---|---|---|
| **P0** | The three demo scenarios run end-to-end through the real pipeline and render in the UI with the deterministic engine | This is the demo. It works offline and is deterministic |
| **P1** | Real public GitHub PR analysis | The primary product workflow |
| **P1** | Gemini contextual reasoning with evidence validation | The differentiator on top of correlation |
| **P2** | Evaluation harness (≥ 10 cases, 3 modes) + `docs/evaluation.md` | Measured value, not claims |
| **P3** | Human review UI, CI workflow, README polish | Completeness |

**Cut line** if behind schedule, dropped in this order:
1. Settings page (link to `policy.yaml` instead)
2. JS/TS symbol diff (Python only)
3. GuardDog on real registry packages (fixtures only)
4. LLM mode in evaluation (report deterministic modes plus a qualitative AI section)
5. CI workflow

Never cut: honest limitations, evidence validation, scanner status reporting.

## 2. Schedule

| Day | Tasks | End-of-day demo |
|---|---|---|
| **Sat 12** | Phase 0 docs ✅ → **T1 Foundation** ✅ | `docker compose up` → health endpoint shows DB OK + all scanner versions; frontend landing renders |
| **Sun 13** | **T2** Ingestion + workspace + diff → **T3** Workflow skeleton + Gitleaks + minimal scoring (**Slice 1**) → **T4** Thin UI | Paste a PR URL / pick the leaked-secret fixture → progress → verdict with a real Gitleaks finding |
| **Mon 14** | **T5** Remaining scanners + dependency diff → **T6** Repository intelligence → **T7** Full risk engine → fixtures A/B/C | All three scenarios produce the expected verdicts via API and UI |
| **Tue 15** | **T8** Gemini + validation → **T9** Report UI + review → **T10** Evaluation → **T11** README + CI | Full demo, evaluation numbers measured |
| **Wed 16** | Buffer: bug fixes, demo script, freeze | MVP |

The parallel agents are used in only two places, where they save real time: T4 runs alongside T3 (the API contract is fixed in SPEC §8), and authoring the evaluation fixtures (T10a) runs alongside T7/T8.

## 3. Tasks

Each task ends with a **Done when** check that can be run with one command, plus updates to `PROJECT_CONTEXT.md` and `TODO.md`.

### T1 — Foundation (Phase 1)
- Root: `.gitignore`, `.env.example`, `docker-compose.yml` (db, backend, frontend), `Makefile` (`dev`, `up`, `down`, `test`, `lint`, `migrate`, `fmt`), `git init`.
- Backend:
  - `uv` project on Python 3.12
  - FastAPI app factory, `core/config.py` (pydantic-settings), `core/logging.py` (structlog JSON + redaction), `core/errors.py` (problem+json)
  - async SQLAlchemy + Alembic with the initial migration for the 4 tables (SPEC §7)
  - `/api/v1/health/live` and `/health/ready`, which checks the DB and runs `--version` on each scanner
- `backend/Dockerfile`: Python 3.12-slim, non-root user, git, pinned gitleaks + osv-scanner binaries (checksum-verified, arch-aware for arm64/amd64), `uv tool install semgrep guarddog`. **This de-risks the scanner install on day 1.** (Semgrep rule-pack vendoring moved to T5, where the rules are first used.)
- Frontend: Next.js (App Router, TS strict) + Tailwind + shadcn/ui init + TanStack Query provider. Landing page shell with the headline, rewrites `/api/*` → backend.
- Tests: pytest + pytest-asyncio set up; tests for health, config and logging redaction. Vitest set up with one smoke test.
- **Done when:** `make up && curl localhost:8000/api/v1/health/ready` shows `db: ok` and 4 scanner versions; `make test` passes; `localhost:3000` renders the landing page.

### T2 — Ingestion (Phase 2)
- `core/pr_url.py` + tests (security model §12 cases).
- `core/http.py`: allowlisted httpx client + tests.
- `ingestion/github.py`: PR + repo metadata, rate-limit handling, optional token. Tested with `respx` mocks.
- `ingestion/workspace.py`: hardened git (security model §5), merge base, head checkout, base copies of changed files.
- `ingestion/fixture.py`: fixture → temporary git repo.
- `ingestion/diff.py`: `--numstat -z` + unified diff → `ChangedFile`, hunks, added-line sets.
- Fixture `fixtures/scenarios/leaked-secret/` (Python app; the PR adds a fake AWS-format key in `config/settings.py`, using an obviously fake value of the right shape).
- **Done when:** `make test` passes, including a test that materialises the fixture and asserts changed files/hunks, and a symlink-escape test.

### T3 — Workflow skeleton + Slice 1 (Phases 3, 5, 6 thin)
- `workflow/` LangGraph graph with all nodes from architecture §5. Nodes not yet implemented return an explicit `ScannerRun(status=skipped, reason="not_implemented")`: **visible, never faked**.
- `workflow/tracking.py` step recording; `services/analysis_runner.py` (semaphore, startup recovery, workspace cleanup).
- `scanners/runner.py` (scrubbed env, limits) + `scanners/gitleaks.py` (argv + parser + fixtures-based tests).
- `risk_engine/`: normalise, gate G1, coverage rule, bands; template summary.
- API: `POST /analyses`, `GET /analyses/{id}`, `GET /analyses/{id}/report`, `GET /demo/scenarios`, `POST /demo/scenarios/{key}/analyses`; review token issuance; per-IP quota.
- **Done when:** `make test` passes, and `make demo-secret` (curl script) yields `final_verdict = BLOCK` with one Gitleaks finding, redacted.

### T4 — Thin UI (Phase 7, part 1) — *parallel agent with T3*
- Landing form (RHF + Zod), demo cards, `/analyses/[id]` with step progress (polling) and a minimal report (verdict, score, findings list with provenance badges, coverage, limitations).
- **Done when:** the leaked-secret scenario is clickable end-to-end in the browser; `pnpm test` and `pnpm build` pass.

### T5 — Remaining scanners + dependency intelligence (Phase 3)
- `analysis/dependencies.py`: package.json, package-lock v2/v3, requirements*.txt, pyproject (PEP 621 + Poetry) diffs.
- Vendor pinned Semgrep rule packs into the image at build time; `scanners/semgrep.py` (+ custom CI rules), `scanners/osv.py` (base/head diff), `scanners/guarddog.py`, `scanners/registry.py` (+ fixture `registry.json`).
- `analysis/heuristics.py`: scanner tampering, workflow changes, unpinned actions, permissions.
- Each adapter has parser unit tests on captured sample JSON, plus one integration test marked `@pytest.mark.scanners` that runs inside the container.
- **Done when:** `make test` and `make test-scanners` pass.

### T6 — Repository intelligence (Phase 4)
- `imports_python.py`, `imports_js.py`, `graph.py`, `symbols.py`, `blast_radius.py`, `sensitive_paths.py` + `rules/sensitive_paths.yaml`, `tests_map.py`.
- Fixtures: `silent-breaker` (Python) and `clean-refactor` (Python).
- **Done when:** unit tests assert the exact stale dependents and related tests for `silent-breaker`.

### T7 — Full risk engine (Phase 5)
- Dedup, correlation rules, all six dimensions, gates G1–G3, floors F1–F8, explanation output, re-score on review. `rules/policy.yaml` + `supply_chain_signals.yaml`.
- Fixture `trojan-horse` (npm, synthetic inert package under `packages/`, simulated `registry.json`).
- Unit tests reproduce the risk-model §12 worked examples **exactly**.
- **Done when:** `make demo-all` yields A = HIGH_RISK, B = HIGH_RISK, C = LOW_RISK, leaked-secret = BLOCK.

### T8 — AI reasoning (Phase 6)
- `llm/provider.py`, `llm/gemini.py` (`google-genai`), `llm/context.py`, `llm/prompts.py`, `llm/validator.py`; `route_ai`; capped escalation.
- A stub provider for tests. Validator tests cover fabricated file/line/quote/finding id/vuln id/package. The prompt-injection fixture test runs against the stub.
- **Done when:** `make test` passes without a key. With `GEMINI_API_KEY` set, `make demo-all` shows validated AI insights for A and B and `ai_status=skipped (no_signals)` for C.

### T9 — Report UI + human review (Phase 7, part 2)
- Full report sections (SPEC FR-7), blast-radius layered view (Changed → Direct → Transitive → Tests), dependency intelligence cards with per-signal evidence, finding detail sheet, review dialog (reason required), verdict override, review history. Read-only settings page.
- **Done when:** a reviewer can mark a finding false positive and watch the score and verdict update; `pnpm build` passes.

### T10 — Evaluation (Phase 8)
- **T10a** (*parallel agent*): author ≥ 7 additional labelled fixtures, for ≥ 10 total:
  1. vulnerable dependency bump (real public CVE in an old version)
  2. SQL injection in a route
  3. `pull_request_target` workflow
  4. migration dropping a referenced column
  5. test-only fake secret (FP control)
  6. docs-only PR
  7. legitimate package with a postinstall script (FP control)
  8. "typo fix" description that changes auth logic (intent mismatch)
  9. prompt-injection comment
- **T10b**: `backend/evaluation/run.py` runs every scenario in 3 modes and computes the metrics:
  - precision, recall and false-positive rate
  - verdict accuracy (exact, and within one level)
  - evidence accuracy
  - latency p50/p95 and tokens
- It writes `eval-results/<timestamp>.json` and a markdown table into `docs/evaluation.md`.
- **Done when:** `make eval` completes and `docs/evaluation.md` contains only measured numbers, with the dataset caveats.

### T11 — Docs, CI, packaging (Phase 9)
- README (setup, env, scanners, tests, demo script, limitations, roadmap), `.github/workflows/ci.yml` (ruff, mypy, pytest, scanner image build + scanner tests, frontend lint/test/build, gitleaks on self).
- **Done when:** CI is green on push; a fresh clone + `cp .env.example .env && make up` runs the demo.

## 4. First end-to-end vertical slice (end of T3/T4)

```
UI "leaked-secret" demo card ─▶ POST /demo/scenarios/leaked-secret/analyses
  ─▶ ingest_pr (fixture) ─▶ prepare_workspace (temp git repo, 2 commits) ─▶ analyze_diff
  ─▶ run_gitleaks (real binary, real output)  [other scanner nodes: skipped/not_implemented]
  ─▶ normalise ─▶ score: G1 secret.introduced ─▶ BLOCK ─▶ generate_report ─▶ Postgres
  ─▶ UI polls steps ─▶ renders BLOCK, redacted evidence, coverage "partial: semgrep/osv/guarddog not implemented"
Same path with a real public PR URL via GitHubPublicSource.
```

This slice touches every layer (UI, API, DB, LangGraph, workspace, a real scanner, risk engine, report), and every later task only widens it.

## 5. Implementation risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| Scanner install on arm64 (Semgrep wheels, GuardDog's `yara-python` build) | Medium | Built in T1, not later. Fallback: `platform: linux/amd64` for the backend service (slower under emulation, but works) |
| GitHub 60 req/h unauthenticated | High during dev | Only 2 REST calls per analysis; optional `GITHUB_TOKEN` (fine-grained, public read-only); fixtures for all tests and demos |
| Gemini quota / model id changes | Medium | Model from env; AI is optional and failure-tolerant; CI never calls it |
| LangGraph API changes | Low–Medium | Pin the version in `uv.lock`; the graph is isolated in `workflow/graph.py` |
| Graph accuracy on real repos (aliases, monorepos, dynamic imports) | High | Report `graph_stats` and parse failures as limitations; demo on fixtures where behaviour is known |
| Synthetic-evaluation bias | High | Write some cases after rules are frozen; publish caveats; never claim general accuracy |
| Time overrun | Medium | Cut line (§1); each task leaves the project runnable |
| AV/EDR flagging the inert Scenario A package | Low | Non-functional code, `.invalid` domains, documented; a single directory that can be excluded |

## 6. Phase checklist (mapped to the original phases)

- [x] Phase 0 — Planning and architecture (this document set)
- [x] Phase 1 — Foundation → T1
- [ ] Phase 2 — GitHub PR ingestion → T2
- [ ] Phase 3 — Security scanners → T3 (Gitleaks), T5 (rest)
- [ ] Phase 4 — Repository intelligence → T6
- [ ] Phase 5 — Risk engine → T3 (thin), T7
- [ ] Phase 6 — AI reasoning → T3 (graph), T8
- [ ] Phase 7 — Frontend → T4, T9
- [ ] Phase 8 — Evaluation → T10
- [ ] Phase 9 — Deployment and documentation → T11 (local Docker Compose; hosted deployment is post-MVP)
