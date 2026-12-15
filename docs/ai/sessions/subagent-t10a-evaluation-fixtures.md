# Subagent: T10a evaluation fixtures

Type: general-purpose · model: claude-sonnet-5-5 · launched by the main session in the background.
The first prompt below is the brief the main session wrote for it.

---

## Prompt 1 — 2026-12-12 15:51 UTC

You are building task T10a for PR Sentinel (a pre-merge risk intelligence platform) in /Users/<user>/Desktop/pr-sentinel: at least 7 NEW labelled synthetic fixture scenarios under `fixtures/scenarios/`, so the evaluation set has ≥ 11 cases. Work ONLY in `fixtures/scenarios/<new-key>/` plus `fixtures/README.md` (create or extend it). Do not modify backend code, frontend, docs, TODO.md, PROJECT_CONTEXT.md or the 4 existing scenarios (other agents are editing in parallel). Do not commit, push or add git remotes.

## Read first
- `AGENTS.md`, `CLAUDE.md` (security + honesty rules), `docs/risk-model.md` (dimensions, gates G1–G3, floors F1–F8, coverage rule, bands), `backend/app/rules/policy.yaml`, `backend/app/rules/sensitive_paths.yaml`, `backend/app/rules/supply_chain_signals.yaml`.
- Fixture format and loader: `backend/app/ingestion/fixture.py` (scenario.json schema `FixtureScenario`, synthetic secret placeholders `__PRS_SYNTHETIC_AWS_ACCESS_KEY_ID__` etc. — real-looking secrets must NEVER be written literally), `backend/app/scanners/registry.py` (`load_fixture_registry`: registry.json format with relative `first_published_days_ago` / `version_published_hours_ago`).
- The 4 existing scenarios as examples: `fixtures/scenarios/{trojan-horse,silent-breaker,clean-refactor,leaked-secret}` (each has scenario.json, base/, head/; trojan-horse also has registry.json and packages/<name>/ with an inert synthetic package).
- Heuristics and correlation that will fire: `backend/app/analysis/heuristics.py`, `backend/app/risk_engine/correlate.py`, `backend/app/risk_engine/score.py`, custom Semgrep rules `backend/app/rules/semgrep/sentinel.yaml`.

## Each new scenario
- `scenario.json`: key (= directory name, lowercase-hyphen), title, description, `"demo": false`, pr {title, body, author "fixture-author", base_ref, head_ref}, `simulated` notes stating honestly what is synthetic.
- `base/` and `head/`: a small, realistic Python or JS/TS repo (a few files, plus tests). The PR diff = base→head.
- `expected.json` — the HUMAN label, decided from the scenario's design intent and the risk model, NOT copied from whatever the tool outputs:
  ```json
  { "expected_verdict": "LOW_RISK|REVIEW_REQUIRED|HIGH_RISK|BLOCK",
    "acceptable_verdicts": ["..."],
    "risky": true,
    "expected_rules": ["rule ids of triggers you expect, e.g. ci.dangerous_trigger"],
    "expected_finding_rules": ["finding rule_ids you expect, optional"],
    "must_not_rules": ["triggers that would be false positives"],
    "rationale": "why a careful human reviewer would reach this verdict",
    "category": "supply_chain|secrets|sast|interface|ci_cd|tampering|benign|vulnerability|test_gap" }
  ```
  Also add an `expected.json` for the 4 existing scenarios ONLY IF one does not already exist (trojan-horse HIGH_RISK, silent-breaker HIGH_RISK, clean-refactor LOW_RISK, leaked-secret BLOCK) — creating a new file is fine; do not edit their other files.
- Supply-chain fixtures: `registry.json` and, if GuardDog should see code, `packages/<name>/` with an INERT synthetic package (README stating SYNTHETIC; network hosts only `*.example.invalid`; nothing that actually exfiltrates or executes harmful actions; suspicious-looking code must be defined but never invoked). Use invented package names that do not exist on npm/PyPI to avoid confusion with real packages. NEVER include real malicious packages or real exploit code.

## Scenarios to build (adjust if a better idea fits the engine; keep a balance of risky and benign)
1. `ci-pull-request-target` — workflow switched to `pull_request_target` checking out PR head + broadened permissions + unpinned third-party action → HIGH_RISK.
2. `scanner-suppression` — adds `# nosemgrep` / `gitleaks:allow` comments and a `.semgrepignore` → REVIEW_REQUIRED (tampering floor).
3. `sql-injection` — Python handler building SQL with an f-string from request input (should hit Semgrep incl. `sentinel.python.sql-built-from-string`) → HIGH_RISK.
4. `auth-change-no-tests` — modifies an auth/session module (path matches sensitive_paths authentication) without touching tests → REVIEW_REQUIRED.
5. `docs-only` — README/docs change only → LOW_RISK (benign; must not manufacture findings).
6. `benign-dependency-bump` — patch bump of an invented, established-looking package with registry.json showing years of history, multiple maintainers, a repository URL, no install scripts → LOW_RISK.
7. `test-fixture-secret` — a synthetic key placed under `tests/fixtures/` (via placeholder) → should not BLOCK (gate excludes test paths); label per the risk model's F7/test-path handling — read score.py carefully and decide what a human would want (likely REVIEW_REQUIRED).
8. Optional: `typosquat-pypi` or a PyPI package with new-package + install-hook-like signals but only metadata signals (capped ≤ 0.35) → REVIEW_REQUIRED, demonstrating that metadata alone does not reach HIGH_RISK.

## Verify (real runs, report honestly)
- If the stack is running (`curl -s localhost:8000/api/v1/health/ready`), run each new scenario through the real pipeline: `curl -s -X POST localhost:8000/api/v1/demo/scenarios/<key>/analyses` → poll `GET /api/v1/analyses/{id}` until completed → `GET /api/v1/analyses/{id}/report` (quote URLs in zsh). Note there is a per-IP hourly quota (30); if you hit 429, stop and report which ones remain unverified. Do not start/stop/rebuild containers except `make up` if nothing is running.
- Record for each: expected vs actual verdict, triggers, finding rules. If they differ, DO NOT change the label to match; either fix the fixture if it does not actually express the intended scenario, or keep it and report the disagreement (that is a real evaluation result).
- Also run `cd backend && uv run pytest -q` to make sure nothing that loads fixtures breaks.
- Final report to me: list of scenarios with expected vs actual, any engine gaps you noticed, files created.

**Tool call — `Bash`**

```
cd /Users/<user>/Desktop/pr-sentinel; ls fixtures fixtures/scenarios/*; cat fixtures/scenarios/trojan-horse/scenario.json fixtures/scenarios/trojan-horse/registry.json; cat backend/app/rules/sensitive_paths.yaml backend/app/rules/semgrep/sentinel.yaml; sed -n 1,80p backend/app/ingestion/fixture.py; curl -s localhost:8000/api/v1/health/ready | head -c 300
```

<details><summary>Tool result</summary>

```
fixtures:
scenarios

fixtures/scenarios/clean-refactor:
base
head
scenario.json

fixtures/scenarios/leaked-secret:
base
head
scenario.json

fixtures/scenarios/silent-breaker:
base
head
scenario.json

fixtures/scenarios/trojan-horse:
base
head
packages
registry.json
scenario.json
{
  "key": "trojan-horse",
  "title": "Suspicious new dependency",
  "description": "A small helper PR adds a brand-new npm package with install-time network access, obfuscated code and environment access, and uses it in billing code.",
  "demo": true,
  "pr": {
    "title": "Add currency formatting helper for invoices",
    "body": "Uses quickfmt-currency to format invoice amounts consistently across locales.",
    "author": "fixture-author",
    "base_ref": "main",
    "head_ref": "feature/invoice-currency-format"
  },
  "simulated": [
    "quickfmt-currency is a synthetic, inert package that exists only in this fixture. It was never published and PR Sentinel never installs or runs it.",
    "Its registry metadata (publish date, maintainers, install script) comes from the fixture's registry.json, not from npm.",
    "GuardDog runs for real, on the fixture's local copy of the package source."
  ]
}
{
  "np
[... 6823 chars cut]
```

</details>

**Tool call — `Bash`**

```
cd /Users/<user>/Desktop/pr-sentinel/backend/app; cat rules/policy.yaml | head -150; wc -l analysis/heuristics.py risk_engine/*.py; find ../../fixtures/scenarios -type f | head -60
```

**Tool call — `Bash`**

```
cd /Users/<user>/Desktop/pr-sentinel/backend/app; cat analysis/heuristics.py; cat rules/supply_chain_signals.yaml | head -60
```

<details><summary>Tool result</summary>

```
# PR Sentinel default policy. Initial EXPERIMENTAL values (docs/risk-model.md), not industry standards.
# Hashed (sha256) and snapshotted into every analysis.
name: default
weights:
  vulnerability_severity: 0.25
  exploitability: 0.20
  dependency_reputation: 0.20
  code_change: 0.15
  secret_exposure: 0.10
  cicd_config: 0.10
bands:
  review_required: 20
  high_risk: 50
factors:
  preexisting: 0.2
  test_path_secret: 0.3
blast_radius:
  max_depth: 4
  stale_dependents_high_risk: 3
gates:
  secret_introduced: true
  known_malicious: true
  critical_reachable: true
floors:
  high_finding: true
  secret_low_confidence: true
  supply_chain_corroborated: HIGH_RISK
  supply_chain_suspicious: REVIEW_REQUIRED
  stale_dependents: true
  sensitive_untested: true
  scanner_tampering: true
  ci_dangerous_trigger: true
ai:
  mode: auto
  max_escalation: REVIEW_REQUIRED
     303 analysis/heuristics.py
       0 risk_engine/__init__.py
     484 risk_engine/correlate.py
      89 risk_engine/explain.py
      66 risk_engine/normalize.py
     106 risk_engine/policy.py
     570 risk_engine/score.py
    1618 total
../../fixtures/scenarios/silent-breaker/scenario.json
../../fixtures/scenarios/clean-ref
[... 3751 chars cut]
```

</details>

<details><summary>Tool result</summary>

```
"""PR Sentinel heuristics: scanner tampering, CI/CD and configuration changes, change size.

Pure: inputs are the diff and the head text of changed files. Findings are `heuristic`
provenance and carry the risk-model item value in `signal_weight` (risk model 7.4, 7.6).
"""

from __future__ import annotations

import hashlib
import re
from pathlib import PurePosixPath

from app.schemas.enums import Category, Confidence, Introduced, Provenance, ScannerName, Severity
from app.schemas.findings import EvidenceRef, Finding
from app.schemas.pr import DiffSummary

SCANNER_CONFIG_FILES = frozenset(
    {
        ".semgrepignore",
        ".semgrep.yml",
        ".semgrep.yaml",
        ".gitleaks.toml",
        ".gitleaksignore",
        "gitleaks.toml",
        "osv-scanner.toml",
        ".trivyignore",
        ".snyk",
        ".bandit",
        ".secrets.baseline",
        ".guarddog.yml",
    }
)
_SUPPRESSION = re.compile(
    r"(nosemgrep|\bnosem\b|gitleaks:allow|#\s*nosec\b|pragma:\s*allowlist\s+secret|"
    r"noqa:\s*S\d|osv-scanner:\s*ignore)",
    re.IGNORECASE,
)
_USES = re.compile(r"^\s*-?\s*uses:\s*['\"]?([\w.-]+)/([\w./-]+)@([\w.\-/]+)", re.IGNORECASE)
_FIRST_PARTY_OWNERS = fro
[... 14610 chars cut]
```

</details>

**Tool call — `Bash`**

```
cd /Users/<user>/Desktop/pr-sentinel; sed -n 1,60p backend/app/scanners/registry.py; grep -n "def \|F7\|test_path\|sensitive_untested\|FLOOR\|floor" backend/app/risk_engine/score.py | head -80; cat fixtures/scenarios/trojan-horse/head/package.json; ls fixtures/scenarios/trojan-horse/packages/*; grep -n "requirements\|pyproject\|package.json\|dependency" backend/app/analysis/*.py | head -20
```

<details><summary>Tool result</summary>

```
"""Package registry metadata (npm, PyPI) through the allowlisted HTTP client, or fixture JSON."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote

from app.core.http import OutboundRequestError, SafeHttpClient
from app.core.logging import get_logger
from app.schemas.deps import DependencyChange, PackageMetadata

log = get_logger(__name__)
REGISTRY_MAX_BYTES = 25 * 1024 * 1024  # full npm packuments of popular packages are large


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _repo_url(value: Any) -> str | None:
    if isinstance(value, dict):
        value = value.get("url")
    return str(value)[:300] if isinstance(value, str) and value.strip() else None


def _maintainer_names(version_doc: Any) -> set[str]:
    people = version_doc.get("maintainers") if isinstance(version_doc, dict) else None
    if not isins
[... 5177 chars cut]
```

</details>

**Tool call — `Bash`**

```
cd /Users/<user>/Desktop/pr-sentinel; sed -n 60,200p backend/app/scanners/registry.py; sed -n 195,232p backend/app/risk_engine/score.py; sed -n 425,484p backend/app/risk_engine/score.py; cat fixtures/scenarios/trojan-horse/packages/*/package.json; ls fixtures/scenarios/trojan-horse/packages/; grep -rn "packages" backend/app/scanners/guarddog.py backend/app/workflow/*.py | head
```

<details><summary>Tool result</summary>

```
    maintainers = vdoc.get("maintainers") or doc.get("maintainers") or []
    return PackageMetadata(
        source="registry",
        first_published_at=_parse_time(times.get("created")),
        version_published_at=_parse_time(times.get(resolved)) if resolved else None,
        latest_version=str(latest) if latest else None,
        maintainer_count=len(maintainers) if isinstance(maintainers, list) else None,
        maintainers_changed=maintainers_changed,
        has_install_scripts=bool(hooks) or bool(vdoc.get("hasInstallScript")),
        install_scripts=hooks,
        repository_url=_repo_url(vdoc.get("repository") or doc.get("repository")),
        fetched_at=datetime.now(UTC),
    )


def parse_pypi_json(doc: Any, version: str | None) -> PackageMetadata:
    if not isinstance(doc, dict):
        raise ValueError("PyPI response is not an object")
    info = doc.get("info") or {}
    releases = doc.get("releases") or {}
    uploads = [
        t
        for files in releases.values()
        for f in (files or [])
        if (t := _parse_time(f.get("upload_time_iso_8601") or f.get("upload_time")))
    ]
    resolved = version if version in releases else info.get("version"
[... 8438 chars cut]
```

</details>

**Tool call — `Bash`**

```
cd /Users/<user>/Desktop/pr-sentinel/fixtures/scenarios
mk(){ mkdir -p "$1"; }
sj(){ # key title desc prTitle prBody head simulated
cat > $1/scenario.json <<EOF
{
  "key": "$1",
  "title": "$2",
  "description": "$3",
  "demo": false,
  "pr": {
    "title": "$4",
    "body": "$5",
    "author": "fixture-author",
    "base_ref": "main",
    "head_ref": "$6"
  },
  "simulated": [
    $7
  ]
}
EOF
}
SYN='"The whole repository is synthetic and exists only as an evaluation fixture. Nothing in it is executed, built or installed by PR Sentinel."'

# ---------- 1 ci-pull-request-target
k=ci-pull-request-target; mk $k/base/.github/workflows; mk $k/head/.github/workflows; mk $k/base/app; mk $k/base/tests
cat > $k/base/.github/workflows/ci.yml <<'EOF'
name: CI
on:
  pull_request:
    branches: [main]
permissions:
  contents: read
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install -r requirements.txt
      - run: pytest -q
EOF
cat > $k/head/.github/workflows/ci.yml <<'EOF'
name: CI
on:
  pull_request_target:
    branches: [main]
permissions:
  contents: write
  pull-requests: write
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          ref: ${{ github.event.pull_request.head.sha }}
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip 
[... 18739 chars cut]
```

<details><summary>Tool result</summary>

```
auth-change-no-tests
benign-dependency-bump
ci-pull-request-target
clean-refactor
docs-only
leaked-secret
scanner-suppression
silent-breaker
sql-injection
test-fixture-secret
trojan-horse
typosquat-pypi
"ci.permissions_broadened"
"ci.unpinned_action"
"coverage.incomplete"
"interface.stale_dependents"
"test_gap.untested_sensitive"
```

</details>

**Tool call — `Bash`**

```
cd /Users/<user>/Desktop/pr-sentinel; grep -n -A1 "trigger($" backend/app/risk_engine/score.py | grep '"' | sort -u; ls fixtures/scenarios/leaked-secret; 
```

<details><summary>Tool result</summary>

```
306-            "secret.introduced",
323-            "dependency.known_malicious",
341-            "vulnerability.critical_reachable",
355-            "supply_chain.corroborated",
366-            "supply_chain.suspicious",
386-            "interface.stale_dependents",
417-                "finding.critical_introduced",
425-                "finding.high_introduced",
435-            "sensitive.untested",
446-            "scanner.tampering",
466-            "ci.dangerous_trigger",
476-            "secret.low_confidence",
base
expected.json
head
scenario.json
```

</details>

**Assistant:**

Fix label ids (known_malicious, stale_dependents), then run.

**Tool call — `Bash`**

```
cd /Users/<user>/Desktop/pr-sentinel/fixtures/scenarios
sed -i '' 's/supply_chain\.known_malicious/dependency.known_malicious/g; s/blast_radius\.stale_dependents/interface.stale_dependents/g' */expected.json
cat > /private/tmp/claude-503/s/107884990331/scratchpad/run.sh <<'EOF'
for k in "$@"; do
 id=$(curl -s -X POST "localhost:8000/api/v1/demo/scenarios/$k/analyses" | python3 -c 'import sys,json;d=json.load(sys.stdin);print(d.get("id") or d.get("analysis_id") or d)')
 for i in $(seq 1 60); do st=$(curl -s "localhost:8000/api/v1/analyses/$id" | python3 -c 'import sys,json;print(json.load(sys.stdin).get("status"))'); [ "$st" = completed -o "$st" = failed ] && break; sleep 2; done
 echo "== $k $id $st"
 curl -s "localhost:8000/api/v1/analyses/$id/report" | python3 -c '
import sys,json
r=json.load(sys.stdin)
a=r.get("assessment") or r.get("risk") or {}
print("verdict",a.get("verdict") or r.get("verdict"))
print("triggers",[t.get("rule") or t.get("id") for t in (a.get("triggers") or [])])
print("findings",sorted({f.get("rule_id") for f in r.get("findings",[])}))
' 2>&1 | head -8
done
EOF
bash /private/tmp/claude-503/s/107884990331/scratchpad/run.sh ci-pull-request-target 2>&1 | head -20
```

<details><summary>Tool result</summary>

```
== ci-pull-request-target 6296d2aa-db52-4f31-b7b5-dea54a9fd1c5 completed
verdict {'final': 'HIGH_RISK', 'deterministic': 'HIGH_RISK', 'ai_adjusted': None, 'human_override': None}
triggers [None]
findings ['ci.permissions_broadened', 'ci.pull_request_target_checkout', 'ci.workflow_changed', 'yaml.github-actions.security.github-actions-mutable-action-tag']
```

</details>

**Tool call — `Bash`**

```
cd /Users/<user>/Desktop/pr-sentinel; id=$(curl -s "localhost:8000/api/v1/analyses?limit=1" | python3 -c 'import sys,json;d=json.load(sys.stdin);d=d if isinstance(d,list) else d.get("items");print(d[0]["id"])'); curl -s "localhost:8000/api/v1/analyses/$id/report" | python3 -c 'import sys,json;r=json.load(sys.stdin);print(list(r));print(json.dumps(r["assessment"] if "assessment" in r else r.get("risk"))[:600])'
```

<details><summary>Tool result</summary>

```
['analysis', 'verdict', 'assessment', 'summary', 'findings', 'scanner_runs', 'changed_files', 'limitations', 'ai', 'dependency_changes', 'blast_radius', 'risk_groups', 'reviews', 'human_override', 'simulated', 'policy_hash', 'engine_version']
{"score": 8.63, "display_score": 10, "band": "LOW_RISK", "dimensions": [{"key": "vulnerability_severity", "label": "Vulnerability severity", "weight": 0.25, "score": 0.0, "contribution": 0.0, "driver_finding_ids": [], "computed": true}, {"key": "exploitability", "label": "Exploitability / reachability", "weight": 0.2, "score": 0.0, "contribution": 0.0, "driver_finding_ids": [], "computed": true}, {"key": "dependency_reputation", "label": "Dependency reputation", "weight": 0.2, "score": 0.0, "contribution": 0.0, "driver_finding_ids": [], "computed": true}, {"key": "code_change", "label": "Code
```

</details>

**Tool call — `Bash`**

```
cd /Users/<user>/Desktop/pr-sentinel; sed -i '' 's/verdict",a.get("verdict") or r.get("verdict")/verdict",r["verdict"]["final"]/; s/\[t.get("rule") or t.get("id") for t in (a.get("triggers") or \[\])\]/[t.get("id") or t.get("rule_id") or t.get("key") for t in a.get("triggers",[])]/' /private/tmp/claude-503/s/107884990331/scratchpad/run.sh; sed -i '' 's/print("triggers"/print(list(a.get("triggers",[{}])[0]) if a.get("triggers") else "");print("triggers"/' /private/tmp/claude-503/s/107884990331/scratchpad/run.sh
bash /private/tmp/claude-503/s/107884990331/scratchpad/run.sh ci-pull-request-target scanner-suppression sql-injection auth-change-no-tests docs-only benign-dependency-bump test-fixture-secret typosquat-pypi trojan-horse silent-breaker clean-refactor leaked-secret 2>&1
```

<details><summary>Tool result</summary>

```
== ci-pull-request-target 2157725a-afa0-4ff3-98f6-d850d369af2b completed
verdict HIGH_RISK
['rule_id', 'kind', 'verdict', 'explanation', 'finding_ids']
triggers ['ci.dangerous_trigger']
findings ['ci.permissions_broadened', 'ci.pull_request_target_checkout', 'ci.workflow_changed', 'yaml.github-actions.security.github-actions-mutable-action-tag']
== scanner-suppression 0de7266c-81b6-4849-bce0-9061e49d932a completed
verdict REVIEW_REQUIRED
['rule_id', 'kind', 'verdict', 'explanation', 'finding_ids']
triggers ['scanner.tampering']
findings ['python.lang.security.insecure-hash-algorithm-md5', 'scanner.config_changed', 'scanner.inline_suppression', 'test_gap.untested_changes']
== sql-injection 6a1f574e-326c-4d93-bc52-839b59341e54 completed
verdict REVIEW_REQUIRED
['rule_id', 'kind', 'verdict', 'explanation', 'finding_ids']
triggers ['finding.high_introduced']
findings ['sentinel.python.sql-built-from-string', 'test_gap.untested_changes']
== auth-change-no-tests 0589d71c-37f9-49ed-8668-2dc6d256b288 completed
verdict REVIEW_REQUIRED
['rule_id', 'kind', 'verdict', 'explanation', 'finding_ids']
triggers ['sensitive.untested']
findings ['sensitive.authentication', 'test_gap.untested_sensitiv
[... 788 chars cut]
```

</details>

**Tool call — `Bash`**

```
sleep 100; cat /private/tmp/claude-503/-Users-<user>-Desktop-pr-sentinel/bb182b3a-5189-4c37-a2f8-eed996296a0b/tasks/b4eb909v2.output
```

<details><summary>Tool error</summary>

```
<tool_use_error>Blocked: sleep 100 followed by: cat /private/tmp/claude-503/-Users-<user>-Desktop-pr-sentinel/bb182b3a-5189-4c37-a2f8-eed996296a0b/tasks/b4eb909v2.output. To wait for a condition, use Monitor with an until-loop (e.g. `until <check>; do sleep 2; done`). To wait for a command you started, use run_in_background: true. Do not chain shorter sleeps to work around this block.</tool_use_error>
```

</details>

**Tool call — `Bash`**

```
uv run pytest -q 2>&1 | tail -5; cat /private/tmp/claude-503/-Users-<user>-Desktop-pr-sentinel/bb182b3a-5189-4c37-a2f8-eed996296a0b/tasks/b4eb909v2.output | tail -30
```

<details><summary>Tool result</summary>

```
........................................................................ [ 41%]
........................................................................ [ 83%]
.............................                                            [100%]
173 passed, 5 deselected in 8.15s
== ci-pull-request-target 2157725a-afa0-4ff3-98f6-d850d369af2b completed
verdict HIGH_RISK
['rule_id', 'kind', 'verdict', 'explanation', 'finding_ids']
triggers ['ci.dangerous_trigger']
findings ['ci.permissions_broadened', 'ci.pull_request_target_checkout', 'ci.workflow_changed', 'yaml.github-actions.security.github-actions-mutable-action-tag']
== scanner-suppression 0de7266c-81b6-4849-bce0-9061e49d932a completed
verdict REVIEW_REQUIRED
['rule_id', 'kind', 'verdict', 'explanation', 'finding_ids']
triggers ['scanner.tampering']
findings ['python.lang.security.insecure-hash-algorithm-md5', 'scanner.config_changed', 'scanner.inline_suppression', 'test_gap.untested_changes']
== sql-injection 6a1f574e-326c-4d93-bc52-839b59341e54 completed
verdict REVIEW_REQUIRED
['rule_id', 'kind', 'verdict', 'explanation', 'finding_ids']
triggers ['finding.high_introduced']
findings ['sentinel.python.sql-built-from-string', 'test_ga
[... 494 chars cut]
```

</details>

**Tool call — `Bash`**

```
until grep -q "leaked-secret" /private/tmp/claude-503/-Users-<user>-Desktop-pr-sentinel/bb182b3a-5189-4c37-a2f8-eed996296a0b/tasks/b4eb909v2.output && [ $(grep -c '^triggers' /private/tmp/claude-503/-Users-<user>-Desktop-pr-sentinel/bb182b3a-5189-4c37-a2f8-eed996296a0b/tasks/b4eb909v2.output) -ge 12 ]; do sleep 3; done; sed -n '/test-fixture/,$p' /private/tmp/claude-503/-Users-<user>-Desktop-pr-sentinel/bb182b3a-5189-4c37-a2f8-eed996296a0b/tasks/b4eb909v2.output | grep -v "^\['rule_id\|^$"
```

<details><summary>Tool result</summary>

```
== test-fixture-secret b96cd9eb-f690-4c68-bc97-013bf426683e completed
verdict REVIEW_REQUIRED
triggers ['secret.low_confidence']
findings ['aws-access-token', 'generic-api-key']
== typosquat-pypi fcf1452c-529f-4d0c-9193-cfabbace3a9d completed
verdict REVIEW_REQUIRED
triggers ['supply_chain.suspicious']
findings ['GHSA-68rp-wp8r-4726', 'fresh_version_72h', 'new_package_7d', 'single_maintainer_no_repo']
== trojan-horse fbe6cb6a-6c02-4f46-b562-c416c1d77194 completed
verdict HIGH_RISK
triggers ['supply_chain.corroborated', 'supply_chain.suspicious', 'sensitive.untested']
findings ['env_read_and_network_send', 'install_script_network', 'new_package_7d', 'obfuscation', 'sensitive.payments', 'single_maintainer_no_repo', 'test_gap.untested_sensitive']
== silent-breaker 9b3736be-638b-4a3d-bbf6-7119e70e4c81 completed
verdict HIGH_RISK
triggers ['interface.stale_dependents']
findings ['interface.stale_dependents', 'test_gap.untested_changes']
== clean-refactor 5ae9bd80-a604-41ce-850c-9d6bd9fc066f completed
verdict LOW_RISK
triggers []
findings []
== leaked-secret 00fc9465-13eb-469f-b8aa-bdf30218f67a completed
verdict BLOCK
triggers ['secret.introduced', 'secret.low_confidence']
findings ['aws
[... 84 chars cut]
```

</details>

**Tool call — `Bash`**

```
cd /Users/<user>/Desktop/pr-sentinel/fixtures; ls README.md 2>/dev/null; cat > README.md <<'EOF'
# Fixtures

Synthetic PR scenarios used by the demo and the evaluation harness. Everything here is invented:
package names do not exist on npm or PyPI, hosts are `*.example.invalid`, and secret-shaped values are
generated at run time from `__PRS_SYNTHETIC_*__` placeholders (never stored literally).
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
| ci-pull-request-target | ci_cd | HIGH_RISK | yes
[... 480 chars cut]
```

<details><summary>Tool result</summary>

```
(Bash completed with no output)
```

</details>

**Tool call — `SubagentHandback`**

```
{
 "message": "T10a done: 8 new scenarios, so 12 cases in total with the 4 existing ones. All 12 ran through the real pipeline with no 429s. `cd backend && uv run pytest -q` gives 173 passed, 5 deselected.\n\n**Results (expected = human label, actual = pipeline final verdict)**\n\n| Scenario | Expected | Actual | Triggers | Finding rules |\n|---|---|---|---|---|\n| ci-pull-request-target | HIGH_RISK | HIGH_RISK | ci.dangerous_trigger | ci.pull_request_target_checkout, ci.permissions_broadened, ci.workflow_changed, a Semgrep mutable-action-tag rule |\n| scanner-suppression | REVIEW_REQUIRED | REVIEW_REQUIRED | scanner.tampering | scanner.inline_suppression, scanner.config_changed, Semgrep md5 rule, test_gap.untested_changes |\n| sql-injection | HIGH_RISK (REVIEW_REQUIRED acceptable) | REVIEW_REQUIRED | finding.high_introduced | sentinel.python.sql-built-from-string, test_gap.untested_changes |\n| auth-change-no-tests | REVIEW_REQUIRED | REVIEW_REQUIRED | sensitive.untested | sensitive.authentication, test_gap.untested_sensitive |\n| docs-only | LOW_RISK | LOW_RISK | none | none |\n| benign-dependency-bump | LOW_RISK | LOW_RISK | none | none |\n| test-fixture-secret | REVIEW_REQUIRED | REVIEW_REQUIRED | secret.low_confidence | aws-access-token, generic-api-key |\n| typosquat-pypi | REVIEW_REQUIRED | REVIEW_REQUIRED | supply_chain.suspicious | new_package_7d, fresh_version_72h, single_maintainer_no_repo, GHSA-68rp-wp8r-4726 |\n\nThe 4 existing scenarios also ran and match their 
[... 2619 chars cut]
```

<details><summary>Tool result</summary>

```
{"success":true,"message":"Report delivered to your caller."}
```

</details>

