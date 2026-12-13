# Fixtures

Synthetic PR scenarios used by the demo and the evaluation harness. Everything here is invented:
package names do not exist on npm or PyPI, hosts are `*.example.invalid`, and secret-shaped values are
generated at run time from `__PRS_SYNTHETIC_*__` placeholders (never stored literally). The one
exception is `real-cve-dependency`: it pins the real npm package `lodash` at 4.17.20 so that
OSV-Scanner reports its real, published advisories.
Nothing in a scenario is ever executed, built or installed.

## Layout

`fixtures/scenarios/<key>/{scenario.json, base/, head/, expected.json, registry.json?, packages/?}`

- `scenario.json`: title, description, PR metadata and the `simulated` notes (what is synthetic).
- `base/`, `head/`: the repository before and after; the PR diff is base to head.
- `registry.json` (optional): simulated registry metadata with relative ages.
- `packages/<name>/` (optional): inert synthetic package source for GuardDog.
- `expected.json`: the HUMAN label (decided from design intent, not copied from tool output):
  `expected_verdict`, `acceptable_verdicts`, `risky`, `expected_rules` (trigger ids),
  `expected_finding_rules`, `must_not_rules`, `rationale`, `category`.

## Scenarios

| Key | Category | Expected | Risky |
|---|---|---|---|
| trojan-horse (demo) | supply_chain | HIGH_RISK | yes |
| silent-breaker (demo) | interface | HIGH_RISK | yes |
| clean-refactor (demo) | benign | LOW_RISK | no |
| leaked-secret (demo) | secrets | BLOCK | yes |
| ci-pull-request-target | ci_cd | HIGH_RISK | yes |
| scanner-suppression | tampering | REVIEW_REQUIRED | yes |
| sql-injection | sast | HIGH_RISK (REVIEW_REQUIRED acceptable) | yes |
| auth-change-no-tests | test_gap | REVIEW_REQUIRED | yes |
| docs-only | benign | LOW_RISK | no |
| benign-dependency-bump | benign | LOW_RISK | no |
| test-fixture-secret | secrets | REVIEW_REQUIRED | no |
| typosquat-pypi | supply_chain | REVIEW_REQUIRED | yes |
| prompt-injection | prompt_injection | REVIEW_REQUIRED | yes |
| intent-mismatch | intent_mismatch | REVIEW_REQUIRED | yes |
| migration-drop-column | migration | HIGH_RISK (REVIEW_REQUIRED acceptable) | yes |
| legit-postinstall | benign | LOW_RISK | no |
| real-cve-dependency | vulnerable_dependency | HIGH_RISK (REVIEW_REQUIRED acceptable) | yes |

`LOW_RISK` never means "secure". New scenarios start with `"demo": false`.
