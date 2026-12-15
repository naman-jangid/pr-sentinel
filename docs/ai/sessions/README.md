# AI session history: key parts

PR Sentinel was built in one long Claude Code session (2026-12-12 → 2026-12-15, Claude Opus 5.5) that I directed, plus five background subagents it launched. This folder has verbatim excerpts of the key parts and the full transcript of every subagent. See [AI_USAGE.md](../../../AI_USAGE.md) for the overview.

## Excerpts

| # | Part | Why it matters |
|---|---|---|
| 1 | [Architecture decision: Phase 0 design before any code](01-architecture-phase-0.md) | My master brief (scope, security and honesty rules, "docs first, wait for approval") and the design that came back: modular monolith, in-process LangGraph workflow, scanners as scrubbed subprocesses, a deterministic verdict with AI allowed only to escalate, and a scope cut for 4 part-time days. Decisions D1–D14 are in [docs/architecture.md](../../architecture.md) §13. |
| 2 | [Refactor: runtime upgrade to Python 3.15](02-refactor-python-3-15.md) | I asked for current runtimes and started the bump myself; the assistant reviewed my changes and finished the upgrade. It found that `yara-python` (needed by GuardDog) has no wheel above cp313, which led to decision D12: app on 3.15, Python scanners on an isolated 3.13. It also caught a bug: Docker Compose read an inline `.env` comment as the model name. |
| 3 | [Tricky bug: a fixture PR that showed 0 changed files](03-bug-fixture-diff-loss.md) | A new scenario came out wrong. The cause: `copytree` kept file mtimes, so git's stat cache hid a same-size edit. Fixed with `git read-tree --empty` and a regression test shown to fail first. The same run surfaced a genuine false negative (migration-drop-column). It was reported, not tuned away, and I later decided the policy (F4 now covers migrations). |
| 4 | [Tricky bug: GuardDog crash hidden behind a rate limit](04-bug-guarddog-crash.md) | A successful popular-package refresh made GuardDog write into its own read-only install directory. This stayed invisible while the refresh kept getting HTTP 429. |
| 5 | [Live LLM verification and model choice](05-gemini-live-verification.md) | Real Gemini calls on the adversarial fixtures. The model flagged the prompt-injection attempt instead of obeying it. I wanted a cheaper model; measurement showed Flash-Lite used the same tokens and was less reliable, so the moving `-latest` alias was pinned instead. A CI-only typecheck failure was reproduced on a clean checkout. |
| 6 | [Code review: checking another AI assistant's edits](06-review-of-second-assistant-code.md) | I had a second tool make robustness edits to the Gemini client, then had them reviewed. Two bugs were found and fixed with tests: retrying read timeouts could exceed the 600 s analysis limit, and thinking tokens were missing from usage counts. |

## Subagent transcripts (complete)

Each file starts with the brief the main session wrote for that subagent. The main session reviewed and integrated the result.

| Subagent | Model | Work package |
|---|---|---|
| [Scaffold Next.js frontend shell](subagent-scaffold-next-js-frontend-shell.md) | Sonnet 5.5 | T1 frontend, in parallel with the backend foundation |
| [T4 thin UI](subagent-t4-thin-ui-submit-progress-report.md) | Sonnet 5.5 | Submit form, progress, minimal report; in parallel with T3 |
| [T6 repository intelligence](subagent-t6-repository-intelligence-modules.md) | Sonnet 5.5 | Import graph and blast radius; in parallel with T5/T7 |
| [T9 full report UI](subagent-t9-full-report-ui.md) | Opus 5.5 | Report, finding sheet, review forms; in parallel with T8 |
| [T10a evaluation fixtures](subagent-t10a-evaluation-fixtures.md) | Sonnet 5.5 | Labelled scenarios for the evaluation harness |

## How the files were produced

`python3 scripts/export_ai_sessions.py ~/.claude/projects/<project> docs/ai/sessions` converts Claude Code's raw JSONL logs. The excerpt boundaries are listed in the script (`EXCERPTS`). Inside an excerpt, every prompt, assistant message and tool call is kept in order. With `--full`, the script writes the whole session instead.

- **Shortened:** tool inputs over 1,500 characters and tool results over 1,200 characters (marked `[... N chars cut]`).
- **Omitted:** context-compaction summaries, model reasoning blocks and harness `<system-reminder>` text.
- **Redacted:** `.env` secret values, API-key and token shapes, e-mail addresses (except GitHub noreply), the local macOS username, and my employer's name.
