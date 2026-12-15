# PR Sentinel

**Don't just scan code. Understand the risk.**

PR Sentinel is a pre-merge risk intelligence platform for pull requests. It runs established open-source scanners (Semgrep, Gitleaks, OSV-Scanner, GuardDog) and fetches package-registry metadata. It then correlates their findings with repository context: what changed, which dependencies moved, which modules import the changed code, which sensitive areas are touched, and whether related tests changed. A **deterministic**, explainable risk engine decides the verdict. Gemini can optionally add contextual reasoning, and every AI citation is checked against real evidence before it is shown.

It complements existing security tools; it does not replace them. **`LOW_RISK` never means "secure"**: it means nothing significant was detected within the analysis performed.

## What it does

| Step | Implementation |
|---|---|
| Ingest | Public GitHub PR URL (strict grammar, metadata via REST, content via hardened git), or a synthetic fixture PR |
| Scan | Semgrep (vendored pinned community rules + custom rules, changed files only), Gitleaks (PR commits only, redacted), OSV-Scanner (base vs head lockfiles), GuardDog (added/changed packages), npm/PyPI registry metadata |
| Understand | Manifest/lockfile diff (npm, PyPI), import graph (Python `ast`, JS/TS imports) → blast radius, changed symbols, stale dependents, related tests, sensitive paths |
| Correlate | Heuristic signals (scanner tampering, risky CI workflows, infra changes), supply-chain signals → package risk, import-level reachability, risk groups |
| Score | Six weighted dimensions (noisy-OR), gates (→ BLOCK), floors (minimum verdict), coverage rule. See [docs/risk-model.md](docs/risk-model.md) |
| Reason (optional) | Gemini with budgeted, untrusted-content-framed context and no tools; evidence validator; may only escalate, capped at `REVIEW_REQUIRED` |
| Review | Reviewer marks findings (confirm / false positive / accept risk / needs investigation) or overrides the verdict with a reason; the engine re-scores stored findings |

Verdicts: `BLOCK`, `HIGH_RISK`, `REVIEW_REQUIRED`, `LOW_RISK`. Every report shows why the verdict was reached (gates, floors, risk groups), which scanners ran and their versions, coverage, and limitations. Findings keep four provenance types apart: scanner, heuristic, AI hypothesis and human-confirmed.

## Quick start

Prerequisites: Docker Desktop (Compose v2) and `make`. Host-side development additionally needs [uv](https://docs.astral.sh/uv/) and Node 24 with pnpm.

```bash
make up                   # creates .env if missing, builds and starts db, backend, frontend
open http://localhost:3000
make demo-all             # runs the demo scenarios through the API and prints verdicts
```

Then either paste a public GitHub PR URL (for example `https://github.com/pallets/markupsafe/pull/538`) or start a demo scenario from the landing page.

Optional configuration in `.env`:

| Variable | Effect |
|---|---|
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Enable AI reasoning (both required; model id from Google's current model list). Without them every analysis is fully deterministic and the report says so. Only public repositories and synthetic fixtures are ever sent. |
| `GITHUB_TOKEN` | Raises the GitHub API limit from 60 to 5,000 requests/hour (read-only public access is enough). |
| `RATE_LIMIT_PER_HOUR` | Analyses per client IP per hour (default 30 locally). |

Postgres is exposed on `localhost:5433`, and the API on `localhost:8000` (docs at `/api/docs`). Both bind to 127.0.0.1 only.

## Demo scenarios

All demo and evaluation scenarios are **synthetic**. Everything simulated is disclosed in the report.

| Scenario | What it shows | Verdict |
|---|---|---|
| Trojan horse | New npm package with install-time network access, obfuscated code and env+network behaviour, imported by billing code. GuardDog runs for real on an inert synthetic package. Registry metadata is simulated. | `HIGH_RISK` (corroborated supply-chain signals) |
| Silent breaker | `Order.total` renamed; three modules (one in billing) still read the old name | `HIGH_RISK` (stale dependents), although the weighted score is only 10 |
| Clean refactor | Behaviour-preserving refactor with updated tests | `LOW_RISK` with no manufactured findings |
| Leaked secret | Synthetic AWS key committed to settings | `BLOCK` (secret gate), value redacted everywhere |

## Evaluation

`make eval` runs 17 labelled scenarios (16 synthetic, 1 with a real vulnerable package) through the real pipeline in three modes: a scanner-only baseline, the deterministic engine, and engine + LLM (only when Gemini is configured). It writes the measured numbers to [docs/evaluation.md](docs/evaluation.md). Read the caveats there: the dataset is small and self-authored, so it shows that designed behaviours work. It is not a general accuracy estimate.

## Development

```bash
make help            # all commands
make test            # backend + frontend tests (starts Postgres if needed; no network, scanners stubbed)
make test-scanners   # real scanner integration tests inside the backend container
make lint            # ruff, ruff format --check, mypy, eslint, tsc
make eval            # evaluation harness → eval-results/ + docs/evaluation.md
```

Project layout: `backend/app/{api,core,schemas,models,persistence,ingestion,scanners,analysis,risk_engine,llm,workflow,services,rules}`, `backend/{migrations,tests,evaluation}`, `frontend/`, `fixtures/scenarios/`, `docs/`. Agent and contributor rules are in [AGENTS.md](AGENTS.md).

## Documentation

| Document | Contents |
|---|---|
| [SPEC.md](SPEC.md) | Requirements, data model, API contracts, acceptance criteria, MVP boundaries |
| [docs/architecture.md](docs/architecture.md) | Components, LangGraph workflow, scanner integration, decision log |
| [docs/risk-model.md](docs/risk-model.md) | Dimensions, gates/floors, worked examples (reproduced by tests) |
| [docs/security-model.md](docs/security-model.md) | Threat model and controls |
| [docs/evaluation.md](docs/evaluation.md) | Method, caveats and measured results |
| [fixtures/README.md](fixtures/README.md) | Scenario format and labels |
| [AI_USAGE.md](AI_USAGE.md) | How AI tools were used to build this: models, workflow, corrections, verification. Config in [.claude/](.claude/README.md), session history in [docs/ai/sessions/](docs/ai/sessions/README.md) |

## Limitations (MVP)

- Public GitHub repositories only; npm and PyPI dependency intelligence; Python/JS/TS import graph.
- Reachability is import-level, not call-graph. Tests are never executed. PR code is never executed, built or installed.
- No accounts: reviews use a per-analysis capability token held by the browser that started the analysis.
- Semgrep community rules are vendored under the Semgrep Rules License, which permits internal use. Review the licence before offering this as a hosted service.

## Security note

PR Sentinel analyses untrusted repositories. In this local-first MVP, scanners run as restricted subprocesses inside the backend container. They get a scrubbed environment, timeouts and resource limits, and no application secrets. **Do not expose this deployment publicly**: a separate secret-free scanner sandbox is required first (see [docs/security-model.md](docs/security-model.md) §6).
