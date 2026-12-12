# CLAUDE.md — Claude Code instructions for PR Sentinel

@AGENTS.md
@PROJECT_CONTEXT.md

The two files imported above are part of these instructions. Read [`TODO.md`](TODO.md) at the start of every session; its top section is the next task.

## Project overview

PR Sentinel is a pre-merge risk intelligence platform: *"Don't just scan code. Understand the risk."*

- Specification: [`SPEC.md`](SPEC.md)
- Design: [`docs/architecture.md`](docs/architecture.md), [`docs/risk-model.md`](docs/risk-model.md), [`docs/security-model.md`](docs/security-model.md)
- Plan: [`docs/implementation-plan.md`](docs/implementation-plan.md)

## Architecture summary

```
Next.js frontend ──(/api rewrite)──▶ FastAPI backend ──▶ PostgreSQL
                                        │
                                        └─ LangGraph workflow (in-process async task)
                                           ingest → workspace → diff → [semgrep | gitleaks |
                                           deps → (osv | guarddog | registry) | graph → blast radius]
                                           → correlate → score (gates/floors) → [Gemini → validate] → report
```

Scanners run as restricted subprocesses with a scrubbed environment inside the non-root backend container (decision D3). The deterministic engine decides; the LLM may only escalate, capped at `REVIEW_REQUIRED`.

## Technology stack

| Area | Stack |
|---|---|
| Backend | Python 3.12 (uv), FastAPI, Pydantic v2, SQLAlchemy 2 (async/asyncpg), Alembic, LangGraph, NetworkX, structlog, httpx |
| AI | Gemini via `google-genai`, behind the `llm/provider.py` abstraction |
| Scanners | Semgrep CE, Gitleaks, OSV-Scanner v2, GuardDog — pinned in `backend/Dockerfile` |
| Frontend | Next.js (App Router), TypeScript strict, Tailwind, shadcn/ui, TanStack Query, React Hook Form, Zod |
| Infra | Docker Compose (db, backend, frontend), GitHub Actions |

## Commands

> Available since T1, except `demo-all` (T7) and `eval` (T10). Run `make help` for the current list.

```bash
make up              # build + start db, backend, frontend → http://localhost:3000, API docs :8000/api/docs
make down            # stop the stack (make clean also deletes the DB volume)
make db              # start only Postgres (host port 5433; a local Postgres may own 5432)
make dev-backend     # backend on the host with reload (scanners show as "missing" on the host)
make dev-frontend    # frontend on the host with hot reload
make migrate         # alembic upgrade head
make test            # backend tests (needs `make db`; DB tests skip if unreachable) + frontend tests
make test-scanners   # scanner integration tests inside the backend container
make lint            # ruff + ruff format --check + mypy + eslint + tsc
make fmt             # ruff --fix + ruff format
make demo-all        # run every fixture scenario via the API and print verdicts
make eval            # evaluation harness (3 modes) → eval-results/ + docs/evaluation.md
```

Direct equivalents: `cd backend && uv run pytest -q`; `cd frontend && pnpm test && pnpm build`.

## Testing

- Write tests alongside code. `analysis/` and `risk_engine/` are pure, so unit-test them directly.
- The worked examples in `docs/risk-model.md` §12 must stay reproduced exactly by tests.
- Tests make no live network calls. Mock HTTP with `respx`, use a stub LLM provider, and use `fixtures/scenarios/*`.
- Scanner integration tests carry `@pytest.mark.scanners` and run inside the container.

## Security restrictions (non-negotiable)

- Never execute, build, import or install code or dependencies from analysed repositories.
- Subprocesses only go through `scanners/runner.py` (argv list, scrubbed env, timeouts, limits). Never use `shell=True`.
- Outbound HTTP only goes through `core/http.py` (host allowlist). Never fetch a user-supplied URL.
- Ignore repository-controlled scanner configuration; report changes to it as tampering.
- LLM input wraps untrusted content in delimiters; the LLM gets no tools; every AI citation passes `llm/validator.py`.
- Never put secrets in code, logs, fixtures, docs or the DB. Fixture "secrets" must be obviously fake but correctly shaped.
- Render untrusted text as plain text in the UI.

## File organisation

```
backend/app/{api,core,schemas,models,persistence,ingestion,scanners,analysis,risk_engine,llm,workflow,services,rules}
backend/{migrations,tests,evaluation}
frontend/{app,components,hooks,services,types,lib,public}   ← Next.js 16: read frontend/AGENTS.md before frontend work
fixtures/scenarios/<key>/{pr.json, base/, head/, expected.json, registry.json?, packages/?}
docs/  scripts/  .github/workflows/
```

## Working mode for this project (limited availability)

The developer is part-time and not continuously available. Work accordingly:

- **Work autonomously within an approved task.** Do not ask for approval on small decisions that are already covered by the docs. Ask only before:
  - architecture changes
  - dependencies not named in the plan
  - destructive operations
  - anything outward-facing, such as pushing or publishing
- **Keep tasks small, and leave the project runnable and tests passing** at the end of every session. If a task cannot be finished, stop at a green checkpoint and record exactly where you stopped.
- **When blocked**, pick the simplest *safe* alternative, record it in `PROJECT_CONTEXT.md` → Known issues, and continue.
- Use parallel subagents only where the plan says they save real time (T4 ∥ T3, T10a ∥ T7/T8). For read-only searches use Explore/general-purpose agents with `model: sonnet` or `haiku`.
- **At the end of each session:**
  1. Update `PROJECT_CONTEXT.md` (status, decisions, known issues).
  2. Update `TODO.md` (tick boxes; rewrite the **NEXT** block with a ready-to-paste prompt).
  3. Reply with a status summary of 5–10 lines: what was done, test results (real), what is demoable, and the **exact next command or prompt**.
