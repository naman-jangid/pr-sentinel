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

## Decisions I made

I set the scope, architecture constraints and review policy before implementation. I wanted a reviewer to be able to trace a verdict back to its evidence even when Gemini was unavailable.

- **Scoring.** I kept the minimum verdict for a new high-severity scanner finding at `REVIEW_REQUIRED` under rule F3. I expanded F4 to cover migrations after the evaluation exposed a missed case.
- **Runtime.** I started the Python 3.15 upgrade in `.python-version`, `Dockerfile` and `pyproject.toml`. Claude completed the upgrade. I chose a small Flash-tier Gemini model to save tokens; Claude compared candidates in live checks and pinned `gemini-3.8-flash`.
- **Review and release.** I reviewed the design, approved dependencies, configured the environment and GitHub repository, and decided which changes to publish. When Cursor made edits during a review, I stopped the edits and had Claude review them before they were committed.

## Work generated with AI

Claude Code generated the application code, tests, 17 fixtures, evaluation tools, Docker configuration, Makefile, CI workflow and documentation for the original build. Claude drafted this account from session logs, and I edited it.

I split the work into separately testable tasks. Claude used parallel agents for the frontend, import analysis and evaluation examples. Cursor checked the design against the requirements and contributed changes to the Gemini client.

Verification included automated tests, checks with real scanners, a public GitHub PR, live Gemini requests and a comparison against the scanner-only baseline. The examples below show where those checks changed the implementation.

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
