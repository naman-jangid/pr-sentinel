# PR Sentinel — Risk Model

The score gives a starting point. Policy rules can raise the verdict when the score alone would hide an important risk. In the Silent breaker demo, for example, three files still use a renamed field. That rule raises a score of 10/100 to `HIGH_RISK`.

The [default policy](../backend/app/rules/policy.yaml) contains experimental weights and thresholds. The [worked examples](#12-worked-examples-default-policy) show how the engine applies them.

## 1. Goals

- Show which findings contributed to the score and which rules set the verdict.
- Use **gates** to block specific changes and **floors** to set a minimum verdict.
- Show which checks ran and where evidence is missing. A low score alone cannot establish that a change is safe.
- Produce the same base verdict for the same inputs and policy. Keep any AI adjustment and human override visible.

## 2. Verdicts (ordered)

| Verdict | Meaning | How it is reached |
|---|---|---|
| `BLOCK` | Confirmed critical issue or explicit policy violation | Gates only |
| `HIGH_RISK` | Significant security or architectural risk | Score ≥ 50 or a floor |
| `REVIEW_REQUIRED` | Potential concern needing engineering investigation | Score 20–49, a floor, coverage rule, or capped AI escalation |
| `LOW_RISK` | No significant risks detected **within the analysis performed** | Score < 20 and no gate/floor/coverage/AI escalation |

`final = max(band(score), gates, floors, coverage_rule, ai_escalation)`. A human override is stored and displayed separately as `human_override`, and becomes the displayed final verdict with its justification shown.

## 3. Normalisation

### 3.1 Severity

| Source | Mapping |
|---|---|
| Semgrep | `ERROR → high`, `WARNING → medium`, `INFO → low`. Custom PR Sentinel rules may declare `critical` in metadata. Rule `metadata.confidence` (HIGH/MEDIUM/LOW) → confidence; default `medium`. |
| OSV | Highest CVSS v3/v4 base score in `severity[]`: ≥ 9.0 critical, ≥ 7.0 high, ≥ 4.0 medium, else low. Without CVSS, use `database_specific.severity` (GHSA), else `medium` with confidence `low`. IDs prefixed `MAL-` (OpenSSF malicious-packages data in OSV) → `critical`, category `supply_chain_signal`, confidence `high`. |
| Gitleaks | Per-rule table: private keys, cloud provider keys and live-token formats → `critical`; service-specific tokens → `high`; `generic-api-key` → `medium`/confidence `low`. Test/fixture/example paths: one level down, confidence `low`. |
| GuardDog | Each matched rule → a signal (§7.3); provenance `heuristic`, severity derived from package risk. |
| PR Sentinel heuristics | Declared in rule definitions (provenance `heuristic`). |

### 3.2 Numeric values used below

```
sev:  critical 1.0 · high 0.7 · medium 0.4 · low 0.15 · info 0
conf: high 1.0 · medium 0.75 · low 0.5
intro: introduced 1.0 · unknown 0.5 · pre_existing 0.2 (policy: preexisting_factor)
```

## 4. Deduplication

Findings merge when they share a **dedup key**:
- Code findings: `(normalised file_path, overlapping line range, category)`. Example: a Semgrep secrets rule and Gitleaks on the same line.
- Dependency vulnerabilities: `(ecosystem, package, version, vuln id ∪ aliases)`. CVE and GHSA aliases collapse.
- Supply-chain signals: `(ecosystem, package, signal_type)`.

Merged findings keep all `sources` and all evidence, take the **max severity**, and raise confidence by one step when ≥ 2 *independent* tools agree. Agreement between the same tool's rules does not count as independent.

## 5. Introduced vs pre-existing

| Source | Rule |
|---|---|
| Semgrep / heuristics on code | Line range intersects lines added in the diff → `introduced`, else `pre_existing` |
| Gitleaks | Always `introduced` (it scans only PR commits) |
| OSV | In the head lockfile but not the base lockfile → `introduced`; in both → `pre_existing`; no base lockfile → `introduced` |
| GuardDog / registry | Attached to added/changed dependencies → `introduced` |
| Blast radius / test gaps / tampering | `introduced` (they describe the change itself) |

Pre-existing findings are shown in a separate section and contribute at `preexisting_factor`. They do not trigger gates or floors.

## 6. Correlation rules → risk groups

Correlation rules group findings so the reviewer sees *one risk with evidence* instead of scattered alerts. They can also adjust reachability. They never invent findings.

| Rule id | Condition | Effect |
|---|---|---|
| `dep.suspicious_and_used` | Added/changed package with supply-chain signals **and** imported by ≥ 1 production module | Group; reachability factor from the importers (§7.2) |
| `dep.vuln_reachable` | Dependency vulnerability whose package is imported by production code | Group; reach ≥ 0.6 |
| `dep.vuln_unused` | Dependency vulnerability with no importer found | Group with note "not imported by analysed code (may be transitive or dynamic)"; reach 0.25 |
| `interface.stale_dependents` | Changed/removed symbol + stale dependents (+ related tests not updated) | Group; feeds floor F2 |
| `sensitive.untested` | Sensitive-category file changed + no related test changed | Group; feeds floor F4 |
| `secret.in_ci_or_config` | Secret finding in a CI/config file | Group; notes broader exposure |
| `scanner.tampering` | Suppression/config change + findings nearby | Group; feeds floor F5 |

## 7. Dimensions

Within each dimension, item values `v_i ∈ [0,1]` combine with a **saturating noisy-OR**:

```
D = 100 × (1 − Π (1 − v_i))
```

One strong item dominates. Many weak items accumulate but never exceed 100. The empty set gives 0.

**Pre-existing backlog (calibration, T7).** Within a dimension, all `pre_existing` items collapse into **one** item (the strongest). On a real PR (pallets/markupsafe#538), 57 pre-existing advisories in an unchanged dev lockfile otherwise pushed an unrelated PR to REVIEW_REQUIRED. The backlog is still listed in the report.

**Heuristic item values.** Heuristic findings carry their table value from this document in `signal_weight`, used instead of `sev x conf`. Supply-chain signals are findings too (one per package and signal), so a reviewer can dismiss a single signal and the package risk is recomputed.

### 7.1 Vulnerability severity — weight 0.25

Items: `sast` and `dependency_vulnerability` findings. `v = sev × conf × intro`.

### 7.2 Exploitability / reachability — weight 0.20

Items: SAST findings, dependency vulnerabilities and suspicious packages. `v = base × reach`, where `base` is `sev × conf × intro` for vulnerabilities and `package_risk` (§7.3) for suspicious packages.

| Reachability evidence | reach |
|---|---|
| Code finding in a test file, or dependency only imported by tests / declared as dev | 0.15 |
| Dependency not imported by any analysed module (transitive/dynamic unknown) | 0.25 |
| Transitive-only (lockfile, not a direct dependency) | 0.4 |
| Production code / imported by a production module | 0.6 |
| In or imported by a sensitive-category module, or a route/entrypoint file | 1.0 |

> **Honest scope:** this is **import-level** reachability, not call-graph reachability. A vulnerable function in an imported package may still be unreachable. The report states this every time reachability is shown.

### 7.3 Dependency reputation — weight 0.20

Per added/changed package, signals from GuardDog, registry metadata and PR Sentinel heuristics. Weights are defined in `rules/supply_chain_signals.yaml`:

| Signal | Category | Weight |
|---|---|---|
| Install-time script present (`preinstall`/`install`/`postinstall`, `setup.py` cmdclass) | install_time_execution | 0.15 |
| Install script invokes network/shell (curl, wget, `node -e`, `child_process`, `subprocess`) | install_time_execution | 0.35 |
| Obfuscation (GuardDog obfuscation rules; large encoded blobs + `eval`/`exec`) | obfuscation | 0.35 |
| Reads env/credentials **and** sends data over the network (GuardDog exfiltration rules) | exfiltration | 0.50 |
| Hardcoded IPs / shady links / suspicious domains | network | 0.25 |
| Shell/process execution in package code | process_execution | 0.20 |
| Typosquatting similarity to a popular package (GuardDog) | metadata_anomaly | 0.30 |
| Package first published < 7 days ago (< 30 days: 0.10) | metadata_anomaly | 0.15 |
| Version published < 72 h before the PR | metadata_anomaly | 0.10 |
| Maintainer set changed between old and new version | metadata_anomaly | 0.20 |
| Single maintainer and no repository link | metadata_anomaly | 0.10 |

```
raw = 1 − Π (1 − w_s)
behavioural = {install_time_execution, obfuscation, exfiltration, network, process_execution}
distinct = number of distinct categories present

if distinct < 2:                          package_risk = min(raw, 0.30)   # one kind of signal is never enough
elif no behavioural category present:     package_risk = min(raw, 0.35)   # metadata alone ≠ malicious
else:                                     package_risk = raw
D3 = 100 × (1 − Π_packages (1 − package_risk))
```

This encodes the product rules directly. A `postinstall` script alone caps at 0.30. A brand-new package with no behavioural signals caps at 0.35. Only **corroborated** behavioural evidence gets high. Every signal is shown with its evidence and the sentence "Heuristic signal — does not prove malicious behaviour".

### 7.4 Code-change risk — weight 0.15

| Item | v |
|---|---|
| Sensitive application category touched (authentication, authorization, payments, migrations, api_contracts) | category weight (0.4–0.6) |
| Changed public interface with stale dependents | `min(0.8, 0.4 + 0.1 × stale_count)` |
| Changed source without any related test change | 0.25 (0.40 if the file is in a sensitive category) |
| API contract or migration file changed | 0.40 |
| Large change: > 500 changed lines 0.15, > 1,500 lines 0.30 | 0.15 / 0.30 |

### 7.5 Secret exposure — weight 0.10

Items: `secret` findings. `v = sev × conf × location`, where location is 0.3 in test/fixture/example paths and 1.0 elsewhere.

### 7.6 CI/CD and configuration — weight 0.10

| Item | v |
|---|---|
| Workflow file changed | 0.20 |
| Semgrep CI findings (e.g. `pull_request_target` + head checkout, `${{ github.event.* }}` script injection) | `sev × conf` |
| Third-party action added without a full-SHA pin (each, cap 3) | 0.15 |
| Permissions broadened (`write-all`, new `contents: write`/`id-token: write`) | 0.30 |
| Dockerfile / IaC / environment config changed | 0.15 |
| Scanner suppression/config added or modified | 0.40 |

## 8. Aggregation and bands

```
score = Σ_d weight_d × D_d        (weights sum to 1.0, validated at load)
band:  score < 20 → LOW_RISK · 20 ≤ score < 50 → REVIEW_REQUIRED · score ≥ 50 → HIGH_RISK
```

The score is stored exactly and **displayed rounded to the nearest 5**, with dimension bars, to avoid implying false precision.

**Why gates and floors carry so much weight:** a weighted sum measures *breadth* of risk. A PR that is dangerous in exactly one dimension (one leaked key, one broken interface) scores low on breadth. Gates and floors capture *depth*. The worked examples (§12) show both effects.

## 9. Gates and floors

Gates and floors consider only findings that are `introduced`, not marked `false_positive` or `accepted_risk`, and (except AI escalation) not `ai_hypothesis`.

| Id | Condition | Verdict |
|---|---|---|
| **G1** `secret.introduced` | Secret, severity ≥ high, confidence ≥ medium, not in a test/fixture/example path | **BLOCK** |
| **G2** `dependency.known_malicious` | OSV `MAL-` advisory for an added/changed package | **BLOCK** |
| **G3** `vulnerability.critical_reachable` | Critical dependency vulnerability or critical SAST finding, confidence high, reach ≥ 0.6 | **BLOCK** |
| F1 `supply_chain.corroborated` | Any package_risk ≥ 0.60 | ≥ HIGH_RISK |
| F2 `interface.stale_dependents` | ≥ 3 stale dependents, or ≥ 1 in a sensitive category → HIGH_RISK; else ≥ 1 → REVIEW_REQUIRED | ≥ REVIEW / HIGH |
| F3 `finding.high_introduced` | Introduced **scanner** finding (heuristic signals have their own floors): critical (not gated) → HIGH_RISK; high with confidence ≥ medium → REVIEW_REQUIRED | ≥ REVIEW / HIGH |
| F4 `sensitive.untested` | Authentication / authorization / payments / migrations file changed, no related test changed (migrations added 2026-12-14) | ≥ REVIEW_REQUIRED |
| F5 `scanner.tampering` | Suppression/config tampering detected | ≥ REVIEW_REQUIRED |
| F6 `ci.dangerous_trigger` | `pull_request_target` workflow checking out PR head, or broadened permissions with an unpinned action | ≥ HIGH_RISK |
| F7 `secret.low_confidence` | Secret not meeting G1 (test path or low confidence) | ≥ REVIEW_REQUIRED |
| F8 `supply_chain.suspicious` | Any package_risk ≥ 0.30 | ≥ REVIEW_REQUIRED |

Every gate and floor can be enabled or disabled in policy. A team may add a stricter policy, e.g. F1 → BLOCK.

## 10. Coverage rule

The [scoring code](../backend/app/risk_engine/score.py) counts gaps. Each applicable scanner that did not succeed adds a gap, as does each item listed as unanalysed.

| Coverage | Meaning |
|---|---|
| High | No recorded gaps |
| Medium | One gap, with no Gitleaks failure or skip |
| Low | Multiple gaps, or a single gap with a failed or skipped Gitleaks run |

If an applicable scanner did not succeed, or coverage is low, `coverage.incomplete` sets a minimum verdict of `REVIEW_REQUIRED`. This applies even when one missing scanner leaves coverage at medium.

## 11. AI escalation and human review

An AI suggestion must pass evidence checks and have at least medium severity and medium confidence. Under the default policy, it can raise `LOW_RISK` to `REVIEW_REQUIRED`. It cannot lower a verdict, trigger a gate or floor, or change the score. The report keeps `deterministic_verdict` and `ai_adjusted_verdict` separate.

A reviewer can record a decision with a reason. The engine uses the saved findings and original policy to recalculate the result without running the scanners again.

| Decision | Effect |
|---|---|
| `false_positive` | Exclude the finding from the score, gates and floors. Keep it in the report. |
| `accept_risk` | Keep the finding in the score, but exclude it from gates and floors. Record the reason. |
| `confirm` or `needs_investigation` | Update the review status and keep the score. |
| `override_verdict` | Show the reviewer’s verdict and reason alongside the computed verdicts. |

Review decisions never change the policy weights.

## 12. Worked examples (default policy)

**Scenario A — Trojan Horse** (synthetic). The PR "Add currency formatting helper for invoices" adds the npm package `quickfmt-currency` (synthetic), imported by `src/billing/invoiceFormat.ts`. No test changes. Simulated signals:
- Install script invoking network (0.35)
- Obfuscated payload (0.35)
- Env read + network send (0.50)
- Published 3 days ago (0.15)
- Single maintainer, no repository link (0.10)

```
package_risk = 1 − (0.65 × 0.65 × 0.50 × 0.85 × 0.90) = 0.84  (≥ 2 behavioural categories → no cap)
D3 = 84 · D2 = 0.84 × reach 1.0 (payments importer) = 84
D4 = 1 − (1 − 0.6 payments)(1 − 0.40 untested sensitive) = 76
score = 0.20×84 + 0.20×84 + 0.15×76 = 45.0 → band REVIEW_REQUIRED
        (unrounded: package_risk 0.8384 → score 44.94, displayed 45; tests assert the exact value)
floors: F1 (0.84 ≥ 0.60) → HIGH_RISK; F4 → REVIEW_REQUIRED
final = HIGH_RISK   ("investigate before merging"; not "malware detected")
```

**Scenario B — Silent Breaker** (synthetic, Python). The PR "Rename order total field for clarity":
- Renames `Order.total` → `Order.total_amount` in `app/shared/models.py`.
- Updates only `app/orders/create.py`.
- `app/billing/invoice.py`, `app/reports/revenue.py` and `app/notifications/email.py` still read `.total`.
- `tests/billing/test_invoice.py` is not updated.

```
D4 = 1 − (1 − min(0.8, 0.4 + 0.3))(1 − 0.25 untested) = 77.5
score = 0.15 × 77.5 = 11.6 → band LOW_RISK   ← breadth alone would miss it
floors: F2 (3 stale dependents, one in payments) → HIGH_RISK
final = HIGH_RISK
```

This failure is genuinely *silent*: Python has no compiler step to catch the rename, so it would fail at runtime.

**Scenario C — Clean PR** (synthetic, Python). A refactor that extracts helpers in `app/utils/formatting.py`, updates `tests/test_formatting.py`, and touches 120 lines with no dependency changes.

```
All dimensions 0 → score 0 → LOW_RISK. Coverage high. AI auto-mode skips (no_signals).
Limitations shown: tests not executed; import-level analysis; scanner rule coverage; AI not invoked.
```

## 13. Policy file

```yaml
# backend/app/rules/policy.yaml — hashed (sha256) and snapshotted into each analysis
name: default
weights: { vulnerability_severity: 0.25, exploitability: 0.20, dependency_reputation: 0.20,
           code_change: 0.15, secret_exposure: 0.10, cicd_config: 0.10 }
bands: { review_required: 20, high_risk: 50 }
factors: { preexisting: 0.2, test_path_secret: 0.3 }
blast_radius: { max_depth: 4, stale_dependents_high_risk: 3 }
gates:  { secret_introduced: true, known_malicious: true, critical_reachable: true }
floors: { supply_chain_corroborated: HIGH_RISK, supply_chain_suspicious: REVIEW_REQUIRED,
          stale_dependents: true, high_finding: true, sensitive_untested: true,
          scanner_tampering: true, ci_dangerous_trigger: true, secret_low_confidence: true }
ai: { mode: auto, max_escalation: REVIEW_REQUIRED }
```

## 14. Known weaknesses and calibration plan

- Calibration already applied: pre-existing items collapse per dimension (section 7).

- Weights, bands and signal weights are hand-set. Phase 8 compares verdicts on ≥ 10 labelled cases and adjusts. The dataset is small and authored alongside the rules (**overfitting risk**), so a few cases will be written *after* the rules are frozen, and results will be reported with that caveat.
- Import-level reachability overestimates exposure for large libraries and underestimates it for dynamic imports.
- Symbol matching for stale dependents is name-based. It can false-positive on common names (`id`, `name`), so changed symbols shorter than 3 characters or in a stoplist are ignored, and confidence is `medium`.
- Registry metadata is unavailable for fixture packages except through the fixture's `registry.json`, which the UI labels "simulated".
