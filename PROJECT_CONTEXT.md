# PR Sentinel — Project overview

PR Sentinel helps reviewers see what a pull request could affect. It compares scanner results with the changed files, dependencies, imports and related tests. Policy rules explain the verdict. Gemini can add suggestions backed by evidence, and a human can record a decision. `LOW_RISK` describes the checks that ran and gives no guarantee of safety.

## How a review works

1. FastAPI accepts a public GitHub pull request or a synthetic example from `fixtures/scenarios/`. The backend creates a temporary Git repository and compares the changes with the base commit.
2. LangGraph runs Semgrep, Gitleaks, dependency analysis and import analysis in parallel. Changes to dependencies determine which packages OSV-Scanner and GuardDog check.
3. The risk engine combines the findings and applies the [scoring rules](docs/risk-model.md). Each analysis stores a copy of [the policy](backend/app/rules/policy.yaml) and its hash.
4. If Gemini runs, the engine checks the evidence behind each suggestion before it can affect the verdict.
5. The Next.js report shows which rules applied and what the checks covered. The browser that started the analysis holds its review token. When a reviewer records a decision through `POST /analyses/{id}/reviews`, the backend recalculates the verdict from the stored findings and original policy.

PostgreSQL stores reports, progress, findings and decisions in four tables. These are `analyses`, `analysis_steps`, `findings` and `review_decisions`.

## Evaluation

In the [17 example pull requests](docs/evaluation.md), 13 needed attention. The scanner-only baseline flagged 9 of those 13. The full engine flagged all 13 without Gemini. It matched the exact expected verdict in 14 cases and an acceptable verdict in all 17. These results apply to the examples in this repository.

## Architecture decisions

The [decision log](docs/architecture.md) explains the alternatives and trade-offs.

| # | Decision |
|---|---|
| D1 | Modular monolith |
| D2 | Asyncio tasks with a semaphore instead of a job queue |
| D3 | Scanners run in the backend container with a restricted environment. Hosting requires a separate sandbox. |
| D4 | Git for diff/content, REST only for metadata |
| D5 | Single LangGraph graph, no checkpointer |
| D6 | Policy sets the base verdict. AI can raise it only as far as `REVIEW_REQUIRED`. |
| D7 | Review capability token, no accounts |
| D8 | Fixture PR source |
| D9 | Server-side policy only |
| D10 | Python `ast` + regex JS/TS imports |
| D11 | Diff-hunk intersection for introduced vs pre-existing |
| D12 | Python 3.15 for the app, Python 3.13 for the scanners and Node 24 for the UI |
| D13 | Gemini via REST through `SafeHttpClient` (no `google-genai` SDK) |
| D14 | `make eval` runs in-process in the backend container |

## Implementation notes

- **Browser settings.** The [design guide](DESIGN.md) defines the colours for each verdict and finding source. The AI switch maps Auto, Always and Off to `auto`, `always` and `never`. It saves the selection in local storage under `prs:ai-mode` and uses memory when storage is unavailable.
- **Local examples.** `make demo-all AI=never` runs all four examples without Gemini. The command waits up to 120 seconds for the backend to start and up to 660 seconds for each analysis. The backend limits each analysis to 600 seconds.
- **Review history.** In a browser test of Silent breaker, accepting the risk of outdated field references changed the verdict from `HIGH_RISK` to `LOW_RISK`. The reviewer’s reason remains in the report.
- **Model selection.** In three separate live checks, `gemini-3.8-flash` returned 11 suggestions that passed evidence validation. The lighter model failed twice in three attempts, once because of an overlong quote and once with HTTP 503. During a later service error, the report recorded the AI failure and kept the base verdict.
- **Frontend builds.** The type check runs `next typegen` before TypeScript so a clean checkout has the generated `LayoutProps` type.
- **Development history.** [AI usage](AI_USAGE.md) describes the division of work, review process and corrections. The [implementation plan](docs/implementation-plan.md) covers the original milestones.

## Runtime and scanner details

The backend uses Python 3.15. Semgrep and GuardDog run in a separate Python 3.13 environment because GuardDog depends on a compatible `yara-python` build. The frontend uses Node 24.

- **Semgrep** uses a pinned set of community rules. The image build verifies their checksums. The first run after a rebuild took about 30 seconds in local testing, compared with about four seconds on later runs.
- **GuardDog** scans a writable copy of each package because it can miss files on read-only mounts. It refreshes its popular-package lists from `packages.ecosyste.ms` and writes them to `/var/cache/guarddog`. These requests run outside the backend’s HTTP client.
- **Gitleaks** checks the commits in the PR. In the leaked-secret example, the score is only 10/100, but the rule for a new credential sets the verdict to `BLOCK`.
- **Gemini** has a 180-second limit per request and a 300-second budget for the whole step. The client retries temporary network and server errors up to twice. A quota error or read timeout ends the request without a retry. In the recorded evaluation, eight calls succeeded and nine hit the quota.
- **Local deployment** binds the backend to `127.0.0.1` and uses the client IP forwarded by Next.js for the hourly quota. The default is 30 analyses per IP. Scanners and the backend share an operating system user. The [roadmap](TODO.md) lists the isolation and network changes needed before hosting.

## Policy decisions

A new high-severity scanner finding with at least medium confidence requires review under rule F3. The SQL injection example illustrates the trade-off. Its expected verdict was high risk, but the policy allows the reviewer to investigate before escalating.

Rule F4 covers migrations after an early evaluation missed a dropped column. If a migration changes without a related test update, the engine now requires review. It still cannot trace the column to every line of application code that reads it.

The engine keeps scanner findings and heuristic warnings separate even when they point to the same line. It groups pre-existing findings by dimension so that a large backlog does not dominate the score.

## Current limitations

- Public GitHub repositories only.
- Python/JS/TS graph analysis only.
- npm + PyPI dependency intelligence only.
- Import-level (not call-graph) reachability.
- The analysis never runs tests from the submitted PR.
- No accounts.
- Local deployment only.
