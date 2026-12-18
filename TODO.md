# PR Sentinel tasks

## Next steps

The local MVP is complete. The remaining work is to check the demo and prepare the submission.

1. Rehearse with Docker Desktop running. Use `make up && make demo-all AI=never`. `AI=never` makes no Gemini call and applies only to that run.
2. Start **Silent breaker** in [the browser](http://localhost:3000) to try the review controls. Show the three files that still read the renamed field, record a decision and explain how the verdict changes.
3. Check the personal introduction in [README.md](README.md) and the contribution details in [AI_USAGE.md](AI_USAGE.md) against your experience.
4. Record the walkthrough, upload it to YouTube as unlisted and check that both the video and [public repository](https://github.com/naman-jangid/pr-sentinel) open while signed out. Include both links and a short bio in the submission email.

## Open demo issues

- [x] Make the AI switch and both submission paths use the same value when browser storage is unavailable, with a test that selects Off with storage blocked and checks for `ai_mode=never` (fixed 18 December 2026).
- [x] Align the CLI wait limit with the backend limit: the CLI now waits 660 seconds and links the report if the analysis is still running (fixed 18 December 2026).
- [x] Support older host Python versions in `scripts/demo.py` (parenthesised exception tuple; checked with Python 3.12, 18 December 2026).

## MVP build history

The original target was 16 December 2026. The sections below record the work by milestone.

## Sat 12 Dec
- [x] Phase 0: SPEC, AGENTS, CLAUDE, PROJECT_CONTEXT, docs (architecture, risk model, security model, implementation plan)
- [x] **T1** Foundation: git init, compose, backend skeleton + health + DB + Alembic, **scanner image (arm64 ✅)**, frontend shell, test setup

## Sun 13 Dec
- [x] **T2** Ingestion: PR URL validator, allowlisted HTTP client, GitHub metadata, hardened workspace, fixture source, diff parser, `leaked-secret` fixture
- [x] **T3** Slice 1: LangGraph skeleton, step tracking, runner, Gitleaks adapter, minimal risk engine (G1 + coverage), analyses/demo API, review token, quota
- [x] **T4** Thin UI *(parallel agent with T3)*: submit form, demo cards, progress, minimal report
- [x] ✅ Checkpoint: the leaked-secret demo and one real public PR work end-to-end in the browser (verified 2026-12-12)

## Mon 14 Dec
- [x] **T5** Semgrep (+ CI rules), OSV (base/head diff), GuardDog, registry metadata, dependency diff, tampering/CI heuristics
- [x] **T6** Import graph (Py/JS/TS), symbol diff, blast radius, sensitive paths, test mapping; `silent-breaker` + `clean-refactor` fixtures
- [x] **T7** Full risk engine (dedup, correlation, 6 dimensions, gates, floors, re-score); `trojan-horse` fixture; worked-example tests
- [x] ✅ Checkpoint: `make demo-all` → A HIGH_RISK, B HIGH_RISK, C LOW_RISK, secret BLOCK (verified 2026-12-12 with real scanners)

## Tue 15 Dec
- [x] **T8** Gemini provider, context packing, prompts, evidence validator, AI routing + capped escalation
- [x] **T9** Full report UI (font fallback fixed in T4), blast-radius view, dependency cards, finding sheet, review + override, settings (read-only)
- [x] **T10a** *(parallel agent)* ≥ 7 more labelled fixtures (≥ 10 total)
- [x] **T10b** Evaluation harness (3 modes) → `docs/evaluation.md` with measured numbers only
- [x] **T11** README, CI workflow, demo script

## Wed 16 Dec
- [x] Live Gemini verification + LLM-mode eval (gemini-3.8-flash, 2026-12-14)
- [x] Missing plan fixtures: prompt injection, intent mismatch, migration drop column, legit postinstall, real-CVE bump (17 scenarios now)
- [x] Dark-mode / laptop-width UI check (dark mode now follows the OS setting; no overflow at 1024 px)
- [x] Push + CI verification (github.com/naman-jangid/pr-sentinel, 2026-12-14)
- [x] AI-usage record: AI_USAGE.md, `.claude/` snapshot, session export in `docs/ai/sessions/` (2026-12-15)
- [x] README polish (2026-12-18): architecture diagram, screenshots, AI reasoning switch (Auto/Always/Off) in the UI, `make demo-all AI=never`, demo script waits for readiness
- [x] Simplified the reviewer documentation, checked the demo changes and updated the evaluation summary (18 December 2026).
- [x] Re-themed the UI from [DESIGN.md](DESIGN.md): indigo and warm greys, no orange or yellow, semantic verdict colours, Inter; README screenshots retaken (18 December 2026).

## Original fallback plan
Settings page → JS/TS symbol diff → GuardDog on real registry packages → LLM mode in evaluation → CI workflow.

## Post-MVP backlog
Secret-free scanner sandbox container (required before hosting) · durable job queue · policy editing UI · analysis reuse cache · tree-sitter · GitHub App / webhooks / PR comments / status checks · Trivy · egress allowlist proxy.
