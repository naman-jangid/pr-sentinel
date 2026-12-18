# TODO — PR Sentinel MVP (target: Wednesday 2026-12-16)

## ▶ NEXT

**Re-theme, then record and submit.** All planned MVP work is done, Gemini is verified live, and the code is on GitHub.

0. *(You + agent)* Re-theme the UI away from the orange/amber look: start a new Claude Code session,
   run `/mcp`, pick `getdesign`, sign in, then ask for a design from getdesign.md applied as the
   Tailwind theme. Keep verdict colours distinguishable; retake the README screenshots in `docs/images/`.
1. *(You, 15 min)* Rehearse with Docker Desktop running:
   `make up && make demo-all AI=never` (no Gemini calls), then open http://localhost:3000. Walk through trojan-horse →
   silent-breaker → clean-refactor → leaked-secret, and accept one risk to show re-scoring.
2. *(You)* Read [AI_USAGE.md](AI_USAGE.md) and fix anything you remember differently (your hand edits especially).
3. *(You)* Share https://github.com/naman-jangid/pr-sentinel with the reviewer once CI is green.
4. If anything breaks during rehearsal, paste into Claude Code:

```
Continue from TODO.md. During the demo rehearsal <describe what happened>. Fix it with a test,
keep CI green, commit and push to origin main (noreply author email only; never push tags).
Finish with PROJECT_CONTEXT.md and TODO.md updated and a short status summary.
```

---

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
- [ ] Buffer: fixes, rehearse demo, freeze

## Cut line (drop in this order if behind)
Settings page → JS/TS symbol diff → GuardDog on real registry packages → LLM mode in evaluation → CI workflow.

## Post-MVP backlog
Secret-free scanner sandbox container (required before hosting) · durable job queue · policy editing UI · analysis reuse cache · tree-sitter · GitHub App / webhooks / PR comments / status checks · Trivy · egress allowlist proxy.
