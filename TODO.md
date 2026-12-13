# TODO — PR Sentinel MVP (target: Wednesday 2026-12-16)

## ▶ NEXT

**Wednesday buffer: verify live Gemini, then rehearse and freeze.** All agent-side plan work is done.

1. *(You, 2 min)* Fix the host toolchain so `make test`/`make lint` work outside Docker:
   `brew upgrade uv && uv python install 3.15`
2. *(You, 2 min)* Put `GEMINI_API_KEY=` and `GEMINI_MODEL=` (a current Flash-tier model id) in `.env`, then `make up`.
3. Paste into Claude Code from the project root, with Docker Desktop running:

```
Continue from TODO.md (Wednesday buffer). GEMINI_API_KEY is now set: run the trojan-horse and
prompt-injection demos with ai_mode=always, fix whatever the live Gemini API rejects (schema,
parsing), then `make eval` for LLM-mode numbers. Check that prompt-injection's AI output is not
steered by the embedded instructions and that intent-mismatch gets intent_alignment=mismatch.
Report results honestly; do not tune labels. Local commits only (never push). Finish with
PROJECT_CONTEXT.md and TODO.md updated and a short status summary.
```

**Decisions waiting for you:**
- (a) GitHub account/remote. CI stays unverified until it is pushed.
- (b) Floor F3: should an introduced *high* scanner finding raise the verdict to HIGH_RISK instead of REVIEW_REQUIRED? Affected cases: sql-injection, real-cve-dependency.
- (c) Floor F4: should it also cover `migrations` (today only auth/authz/payments)? migration-drop-column is LOW_RISK today, a known false negative.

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
- [ ] Live Gemini verification (needs your key) + LLM-mode eval
- [x] Missing plan fixtures: prompt injection, intent mismatch, migration drop column, legit postinstall, real-CVE bump (17 scenarios now)
- [x] Dark-mode / laptop-width UI check (dark mode now follows the OS setting; no overflow at 1024 px)
- [ ] Push + CI verification (after you decide the remote)
- [ ] Buffer: fixes, rehearse demo, freeze

## Cut line (drop in this order if behind)
Settings page → JS/TS symbol diff → GuardDog on real registry packages → LLM mode in evaluation → CI workflow.

## Post-MVP backlog
Secret-free scanner sandbox container (required before hosting) · durable job queue · policy editing UI · analysis reuse cache · tree-sitter · GitHub App / webhooks / PR comments / status checks · Trivy · egress allowlist proxy.
