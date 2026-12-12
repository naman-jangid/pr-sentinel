# PR Sentinel

**Don't just scan code. Understand the risk.**

PR Sentinel is a pre-merge risk intelligence platform for pull requests. It combines findings from established open-source scanners (Semgrep, Gitleaks, OSV-Scanner, GuardDog) with repository context, then produces an evidence-backed, explainable risk assessment. That context covers what changed, which dependencies moved, which modules depend on the change, which sensitive areas it touches, and whether related tests changed. Contextual AI reasoning (Gemini) is optional, and every AI claim is validated against real evidence.

It complements existing security tools; it does not replace them.

## Status

🚧 **Early development: foundation only.** The stack runs: API, database, scanner toolchain and web UI shell. **PR analysis is not implemented yet.** Capabilities described in the design docs are planned, not available.

| Implemented | Planned (see [TODO.md](TODO.md)) |
|---|---|
| Docker Compose stack (Postgres, FastAPI, Next.js) | PR ingestion, scanning, blast radius, risk engine |
| Pinned scanner toolchain in the backend image | Evidence-validated Gemini reasoning |
| Health/readiness API with scanner versions | Risk report UI, human review, demo scenarios |
| Landing page with live system status | Evaluation harness and results |

## Quick start

Prerequisites: Docker Desktop (with Compose v2), `make`. For host-side development you also need [uv](https://docs.astral.sh/uv/) and Node 24 with pnpm.

```bash
cp .env.example .env      # optional: `make up` creates it if missing
make up                   # builds and starts db, backend, frontend
open http://localhost:3000
curl -s localhost:8000/api/v1/health/ready
```

Postgres is exposed on `localhost:5433`, to avoid clashing with a local Postgres on 5432.

## Development

```bash
make help            # all commands
make test            # backend + frontend tests (starts Postgres if needed)
make test-scanners   # scanner integration tests inside the backend container
make lint            # ruff, mypy, eslint, tsc
```

## Documentation

| Document | Contents |
|---|---|
| [SPEC.md](SPEC.md) | Requirements, data model, API contracts, acceptance criteria, MVP boundaries |
| [docs/architecture.md](docs/architecture.md) | Components, LangGraph workflow, scanner integration, decision log |
| [docs/risk-model.md](docs/risk-model.md) | Scoring dimensions, gates/floors, worked examples |
| [docs/security-model.md](docs/security-model.md) | Threat model and controls |
| [docs/implementation-plan.md](docs/implementation-plan.md) | Task plan for the MVP |

## Security note

PR Sentinel analyses untrusted repositories. In the current local-first MVP, scanners run as restricted subprocesses inside the backend container with no application secrets in their environment. **Do not expose this deployment publicly**: a separate secret-free scanner sandbox is required first (see [docs/security-model.md](docs/security-model.md) §6).
