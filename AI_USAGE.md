# AI usage

I wrote the brief, set the architecture and security constraints, and made the product and policy decisions. Claude Code wrote most of the implementation. I reviewed the work and decided which changes to keep.

One example was a database migration that dropped a column. The first evaluation called it low risk. I decided that changes to migrations without related test updates should require review. The engine now flags that case, although it still cannot tell which code reads the dropped column.

The session counts below describe the original build from 12 to 15 December 2026. On 18 December, Codex reviewed the demo changes, ran local checks and simplified the documentation. The same day, Claude Code added the AI mode switch, the README diagram and screenshots, re-themed the UI from a getdesign.md template that I chose ([DESIGN.md](DESIGN.md)), and fixed the two demo issues Codex found (AI switch with blocked storage, CLI wait limit).

## Tools and models

| Tool | Model | Role | Scale |
|---|---|---|---|
| **Claude Code** (CLI) | Claude Opus 5.5 (`claude-opus-5-5`), effort `high` | Main implementer: design docs, application code, tests, fixtures, CI, debugging, verification | One session, 2026-12-12 → 2026-12-15; 1,204 assistant turns; 432 shell commands, 70 file writes, 19 edits |
| Claude Code subagents (built-in `general-purpose`) | Sonnet 5.5 ×4, Opus 5.5 ×1 | Parallel work packages: frontend shell, thin UI, import graph and blast radius, full report UI, evaluation fixtures | 5 background agents, each briefed by the main session and reviewed when it finished |
| Claude in Chrome (MCP) | — | Checking the UI in a real browser | 48 browser actions |
| Cursor agent | `grok-4.7` | Independent second opinion: architecture-versus-requirements reviews (read-only), plus one set of Gemini-client robustness edits on 12-14 | 1 session |
| Gemini API | `gemini-3.8-flash` | **Part of the product**, not a development tool: evidence-validated reasoning inside the analysis pipeline | Measured in [docs/evaluation.md](docs/evaluation.md) |

**Where everything is:**
- Instruction files: [`CLAUDE.md`](CLAUDE.md), [`AGENTS.md`](AGENTS.md) and [`frontend/AGENTS.md`](frontend/AGENTS.md).
- Assistant configuration, memory and MCP: [`.claude/`](.claude/README.md).
- Session history for the key parts: [`docs/ai/sessions/`](docs/ai/sessions/README.md).

## How I ran the work

1. **Spec first, no code.** I wrote a master build prompt covering product scope, architecture constraints, security rules and honesty rules (no fabricated findings or metrics, `LOW_RISK` never means "secure"). I asked for design documents and an explanation before any code. Claude produced `SPEC.md`, `AGENTS.md`, `CLAUDE.md`, the architecture, risk-model, security-model and implementation-plan docs, and a decision log. I approved them before the first line of code.
2. **Context files as the team's memory.** `AGENTS.md` holds the tool-neutral rules, so any assistant works to the same standard. `PROJECT_CONTEXT.md` and `TODO.md` were updated at the end of every task, and the NEXT block was a ready-to-paste prompt. Work therefore carried over across context compactions and between tools.
3. **Small, green tasks (T1–T11).** Every task ended with lint, tests and, where relevant, real-scanner tests, demos and a browser check. Then came a commit and a short status with the exact next command. I work part-time, so the agent worked on its own inside an approved task. It had to come back to me for architecture changes, new dependencies, destructive operations and anything outward-facing (pushing, publishing).
4. **Parallel agents where they saved time.** I asked to "use multi agent when we can save time". The main session split out self-contained packages: T4 alongside T3, T6 alongside T5/T7, and T9 and T10a alongside T8. It wrote each brief, then reviewed and integrated the results.
5. **Independent review.** A second tool (Cursor) reviewed the architecture against the spec without changing code. Its later code edits went back through Claude for review before they were committed (see below).
6. **Live verification before release.** Real scanners ran on a real public PR. Gemini ran live on the adversarial fixtures. The full evaluation ran against a scanner-only baseline, and CI ran on GitHub.

## AI-generated vs written by me

**AI-generated**, reviewed in-session with tests run:
- All application code: FastAPI backend, LangGraph workflow, scanner adapters, risk engine, Next.js UI.
- All tests, the 17 labelled fixtures, the evaluation harness, the Dockerfiles and Compose file, the Makefile and CI.
- All documentation. This file was drafted by Claude from the session logs and edited by me.

**Mine:**
- **The brief.** I wrote the master build prompt and the delivery constraints: 4 part-time days, impact first, never leave the build broken.
- **Every product and policy call.** For example:
  - Floor F3 stays at REVIEW_REQUIRED.
  - Untested migrations count as sensitive under F4.
  - The runtime model.
  - When to push and where.
- **Runtime versions.** I pushed for current versions and started the Python 3.15 bump myself (`.python-version`, `Dockerfile`, `pyproject.toml`); Claude completed it.
- **Environment and secrets.** The `.env` secrets and the GitHub repository setup.
- **Steering the tools.** I stopped Cursor when it began editing during what was meant to be a review, and had its edits reviewed before they were committed.

## Where AI helped most

- **Turning a long product brief into a coherent architecture** with explicit trade-offs, and a scope cut that fit the time available.
- **Applying security-sensitive plumbing consistently:**
  - one subprocess path (argv only, scrubbed environment, rlimits)
  - one outbound HTTP path (host allowlist)
  - prompt-injection framing, and an evidence validator for every AI citation
- **Breadth in little time:**
  - four scanners, with parsers tested on real tool output
  - the import graph and scoring with gates and floors
  - a report UI with human review
  - an evaluation harness with a baseline
- **Debugging real environments:** Docker on arm64, Python wheel availability, Next.js 16 type generation in CI, and Gemini quota and thinking-token behaviour.

## Where AI needed correcting

| Problem | Caught by | Fix |
|---|---|---|
| The initial plan targeted Python 3.12. | Me | Upgraded to 3.15. The Python scanners stay on an isolated 3.13, because `yara-python` has no wheel above cp313 (D12). |
| Claude's `.env.example` put a comment after `GEMINI_MODEL=`, and Docker Compose read the comment as the model name. | Claude, while finishing my upgrade | Comment moved to its own line; config treats `#…` values as unset. |
| A fixture PR showed "0 files changed": the materialiser kept file mtimes, so git's stat cache hid same-size edits. | Claude, when a new scenario came out wrong | `git read-tree --empty` before `git add`, plus a regression test shown to fail before the fix. |
| GuardDog crashed after a successful list refresh (it wrote into its read-only install directory). This was hidden while the refresh kept getting HTTP 429. | Claude, on a later run | Cache location moved to an app-owned directory, seeded at image build. |
| The CI frontend typecheck failed (`LayoutProps` not found). It passed locally only because the types had been generated earlier. | GitHub CI | `next typegen` runs before `tsc`; verified on a clean `git archive` checkout. |
| My first model choice, the `gemini-flash-latest` alias, could change underneath the app, and Flash-Lite looked cheaper. | Measurement | Pinned `gemini-3.8-flash`. Flash-Lite used the same tokens and failed 2 of 3 runs. |
| Cursor's Gemini edits retried read timeouts with a 180 s timeout (worst case about 18 minutes, past the 600 s analysis limit) and did not count thinking tokens. | Claude, in the review I asked for | Timeouts are no longer retried, and the whole AI step has a 300 s budget; a test proves a slow model cannot fail the analysis. Thinking tokens are counted. |
| The evaluation report's LLM column looked like a model result, but 9 of 17 calls had hit the free-tier daily quota. A chat summary also miscounted validated insights (22 instead of 16). | Claude | AI success and failure rows were added, and the report was re-rendered from the saved JSON with the quota failures stated. |
| The migration-drop-column scenario came out LOW_RISK (a false negative). | Claude reported it instead of tuning the engine to its own labels | My policy decision: F4 now covers migrations. |

## How the output was checked

- **Tests** — The original build had 203 backend tests and 52 frontend tests. After the 18 December changes there are 203 backend tests and 55 frontend tests, including three for the AI mode switch (one with browser storage blocked). The worked examples in [docs/risk-model.md](docs/risk-model.md) §12 are reproduced exactly by tests.
- **Static checks:** `make lint` runs ruff, mypy (strict on `schemas`, `analysis`, `risk_engine` and `llm`), eslint and `tsc`.
- **Real tools:** `make test-scanners` runs Semgrep, Gitleaks, OSV-Scanner and GuardDog inside the container. The parsers are tested against output captured from the real tools.
- **End to end:**
  - `make demo-all` (4 scenarios)
  - a real public PR (pallets/markupsafe#538)
  - the UI and the human-review round-trip, checked in Chrome
- **Evaluation:** `make eval` runs 17 labelled scenarios in 3 modes against a scanner-only baseline. The results and caveats are in [docs/evaluation.md](docs/evaluation.md).
- **AI output inside the product:** every Gemini citation must match the real file and lines or it is rejected. AI can only escalate the verdict, and never beyond REVIEW_REQUIRED.
- **Before publishing:**
  - Gitleaks over the full git history and over these AI-usage files
  - GitHub CI (backend, frontend and the full scanner image)

## Commit history

The original build kept individual commits. Claude-assisted commits from that build carry a `Co-Authored-By: Claude Opus 5.5` trailer. Cursor’s edits went into commit `41386cf` after review and are documented here.

Two notes on the history:
- **Author e-mail.** Before the first push I set the commit author to my GitHub noreply address. Contents, messages and trailers were unchanged.
- **Force-pushes.** On 2026-12-14 the branch was briefly force-pushed without the trailers. On 2026-12-15 the original commits, with the same SHAs, were restored. GitHub's activity log shows both pushes.
