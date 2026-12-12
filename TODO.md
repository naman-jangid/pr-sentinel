# TODO — PR Sentinel MVP (target: Wednesday 2026-12-16)

## ▶ NEXT

**Sunday batch — T2 Ingestion → T3 Slice 1 ∥ T4 Thin UI.** Paste this into Claude Code from the project root, with Docker Desktop running:

```
Continue with Sunday's tasks from TODO.md: T2 (Ingestion), then T3 (Slice 1) with T4 (Thin UI)
in a parallel agent, as described in docs/implementation-plan.md §3. Work autonomously; ask only
before architecture changes or unplanned dependencies. Make a local git commit at each green
checkpoint (after T1 state, after T2, after T3+T4). If something blocks, stop at the last green
checkpoint. Finish with PROJECT_CONTEXT.md and TODO.md updated and a short status summary with
the exact next command.
```

Quick health check of the current state (optional):

```bash
cd ~/Desktop/pr-sentinel && make up && curl -s localhost:8000/api/v1/health/ready
```

Then open http://localhost:3000. The System status card should show every check as `ok`.

---

## Sat 12 Dec
- [x] Phase 0: SPEC, AGENTS, CLAUDE, PROJECT_CONTEXT, docs (architecture, risk model, security model, implementation plan)
- [x] **T1** Foundation: git init, compose, backend skeleton + health + DB + Alembic, **scanner image (arm64 ✅)**, frontend shell, test setup

## Sun 13 Dec
- [ ] **T2** Ingestion: PR URL validator, allowlisted HTTP client, GitHub metadata, hardened workspace, fixture source, diff parser, `leaked-secret` fixture
- [ ] **T3** Slice 1: LangGraph skeleton, step tracking, runner, Gitleaks adapter, minimal risk engine (G1 + coverage), analyses/demo API, review token, quota
- [ ] **T4** Thin UI *(parallel agent with T3)*: submit form, demo cards, progress, minimal report
- [ ] ✅ Checkpoint: the leaked-secret demo and one real public PR work end-to-end in the browser

## Mon 14 Dec
- [ ] **T5** Semgrep (+ CI rules), OSV (base/head diff), GuardDog, registry metadata, dependency diff, tampering/CI heuristics
- [ ] **T6** Import graph (Py/JS/TS), symbol diff, blast radius, sensitive paths, test mapping; `silent-breaker` + `clean-refactor` fixtures
- [ ] **T7** Full risk engine (dedup, correlation, 6 dimensions, gates, floors, re-score); `trojan-horse` fixture; worked-example tests
- [ ] ✅ Checkpoint: `make demo-all` → A HIGH_RISK, B HIGH_RISK, C LOW_RISK, secret BLOCK

## Tue 15 Dec
- [ ] **T8** Gemini provider, context packing, prompts, evidence validator, AI routing + capped escalation
- [ ] **T9** Fix landing-page font fallback; full report UI, blast-radius view, dependency cards, finding sheet, review + override, settings (read-only)
- [ ] **T10a** *(parallel agent)* ≥ 7 more labelled fixtures (≥ 10 total)
- [ ] **T10b** Evaluation harness (3 modes) → `docs/evaluation.md` with measured numbers only
- [ ] **T11** README, CI workflow, demo script

## Wed 16 Dec
- [ ] Buffer: fixes, rehearse demo, freeze

## Cut line (drop in this order if behind)
Settings page → JS/TS symbol diff → GuardDog on real registry packages → LLM mode in evaluation → CI workflow.

## Post-MVP backlog
Secret-free scanner sandbox container (required before hosting) · durable job queue · policy editing UI · analysis reuse cache · tree-sitter · GitHub App / webhooks / PR comments / status checks · Trivy · egress allowlist proxy.
