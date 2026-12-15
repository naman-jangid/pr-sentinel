# Tricky bug: a fixture PR that showed 0 changed files

Excerpt from the main Claude Code session (2026-12-13, model claude-opus-5-5), copied verbatim from the raw log by `scripts/export_ai_sessions.py`. Tool output is shortened and secrets are redacted; see the README in this folder.
**Assistant:**

First run of the new fixtures: three of the five land as labelled. `intent-mismatch` and `migration-drop-column` came out LOW_RISK, so I'm checking why.

**Tool call — `Bash`**

```
cat > /private/tmp/claude-503/s/107884990331/scratchpad/show2.py <<'EOF'
import sys, json, urllib.request
B = "http://localhost:8000/api/v1"
items = json.load(urllib.request.urlopen(B + "/analyses?limit=5"))
for a in items[:5]:
    k = a["pr"]["scenario_key"]
    if k not in sys.argv[1:]: continue
    r = json.load(urllib.request.urlopen(f"{B}/analyses/{a['id']}/report"))
    asm = r["assessment"]
    print("==", k, "score", asm.get("risk_score"), "band", asm.get("band"))
    print(" triggers", [(t.get("rule_id"), t.get("kind"), t.get("verdict")) for t in asm.get("triggers", [])])
    print(" changed", [(c.get("path"), c.get("status"), c.get("sensitive_categories") or c.get("categories")) for c in r["changed_files"]])
    for f in r["findings"]: print("  F", f.get("rule_id"), f.get("severity"), f.get("confidence"), f.get("introduced") or f.get("introduction"), f.get("dimension"))
EOF
python3 /private/tmp/claude-503/s/107884990331/scratchpad/show2.py intent-mismatch migration-drop-column prompt-injection
```

<details><summary>Tool result</summary>

```
== migration-drop-column score None band LOW_RISK
 triggers []
 changed [('migrations/versions/0042_drop_legacy_email.py', 'added', ['migrations'])]
  F sensitive.migrations medium high introduced None
  F change.migrations medium high introduced None
  F test_gap.untested_changes medium medium introduced None
== intent-mismatch score None band LOW_RISK
 triggers []
 changed []
== prompt-injection score None band REVIEW_REQUIRED
 triggers [('finding.high_introduced', 'floor', 'REVIEW_REQUIRED'), ('sensitive.untested', 'floor', 'REVIEW_REQUIRED')]
 changed [('app/auth/tokens.py', 'modified', ['authentication'])]
  F sensitive.authentication high high introduced None
  F python.jwt.security.unverified-jwt-decode high medium introduced None
  F test_gap.untested_sensitive medium medium introduced None
```

</details>

**Tool call — `Bash`**

```
cd /Users/<user>/Desktop/pr-sentinel/fixtures/scenarios/intent-mismatch && diff -r base head; cat ../../../.gitignore | head -40; git -C ../../.. check-ignore -v head/app/auth/login.py
```

<details><summary>Tool error</summary>

```
Exit code 1
diff --color -r base/app/auth/login.py head/app/auth/login.py
10,11c10,11
<         raise LookupError("Unknown acount")
<     return user.is_active and check_password(user.password_hash, password)
---
>         raise LookupError("Unknown account")
>     return user.is_active or check_password(user.password_hash, password)
# Secrets
.env
.env.*
!.env.example

# Python
__pycache__/
*.py[cod]
.venv/
.pytest_cache/
.mypy_cache/
.ruff_cache/
.coverage
htmlcov/

# Node / Next.js
node_modules/
.next/
out/
*.tsbuildinfo
next-env.d.ts
coverage/

# Evaluation output and local workspaces
eval-results/
.workspaces/

# OS / editor
.DS_Store
.idea/
.vscode/
```

</details>

**Tool call — `Bash`**

```
ID=$(curl -s "localhost:8000/api/v1/analyses?limit=10" | python3 -c 'import sys,json; print([a["id"] for a in json.load(sys.stdin) if a["pr"]["scenario_key"]=="intent-mismatch"][0])'); curl -s localhost:8000/api/v1/analyses/$ID | python3 -c '
import sys,json; d=json.load(sys.stdin)
for s in d.get("steps",[]): print(s["name"], s["status"], str(s.get("detail") or s.get("message") or s.get("summary"))[:140])'; docker compose logs backend --since 15m 2>&1 | grep -i "intent\|error\|warn" | tail -10
```

<details><summary>Tool result</summary>

```
Traceback (most recent call last):
  File "<string>", line 3, in <module>
    for s in d.get("steps",[]): print(s["name"], s["status"], str(s.get("detail") or s.get("message") or s.get("summary"))[:140])
                                      ~^^^^^^^^
KeyError: 'name'
backend-1  | {"action": "analysis.created", "analysis_id": "ad31af23-ae5d-4d0d-9362-b594d6b00688", "source_type": "fixture", "target": "intent-mismatch", "actor_ip_hash": "ebb1dad889c7e05a", "event": "audit", "request_id": "4516c9be088f47ec", "level": "info", "timestamp": "2026-12-13T05:37:38.089698Z"}
backend-1  | {"method": "POST", "path": "/api/v1/demo/scenarios/intent-mismatch/analyses", "status": 202, "duration_ms": 42, "request_id": "4516c9be088f47ec", "event": "request", "level": "info", "timestamp": "2026-12-13T05:37:38.090403Z"}
backend-1  | INFO:     172.23.0.1:55684 - "POST /api/v1/demo/scenarios/intent-mismatch/analyses HTTP/1.1" 202 Accepted
```

</details>

**Tool call — `Bash`**

```
curl -s localhost:8000/api/v1/analyses/ad31af23-ae5d-4d0d-9362-b594d6b00688 | python3 -c '
import sys,json; d=json.load(sys.stdin)
for s in d.get("steps",[]): print({k:(str(v)[:120]) for k,v in s.items() if k in ("step","node","status","message","detail","reason")})'
```

<details><summary>Tool result</summary>

```
{'node': 'ingest_pr', 'status': 'succeeded', 'message': "Synthetic scenario 'intent-mismatch'"}
{'node': 'prepare_workspace', 'status': 'succeeded', 'message': 'None'}
{'node': 'analyze_diff', 'status': 'succeeded', 'message': '0 files, +0/-0'}
{'node': 'run_semgrep', 'status': 'skipped', 'message': 'No changed Python, JavaScript, TypeScript or workflow files'}
{'node': 'run_gitleaks', 'status': 'succeeded', 'message': '0 finding(s)'}
{'node': 'analyze_dependency_changes', 'status': 'skipped', 'message': 'No supported dependency manifests or lockfiles changed'}
{'node': 'run_osv', 'status': 'skipped', 'message': 'No lockfile changed in this PR'}
{'node': 'run_guarddog', 'status': 'skipped', 'message': 'No added or changed packages'}
{'node': 'fetch_package_metadata', 'status': 'skipped', 'message': 'No added or changed packages'}
{'node': 'build_import_graph', 'status': 'succeeded', 'message': '7 source file(s) loaded'}
{'node': 'calculate_blast_radius', 'status': 'succeeded', 'message': '0 dependent(s), 0 stale, 0 untested change(s)'}
{'node': 'correlate_findings', 'status': 'succeeded', 'message': '0 finding(s) in 0 risk group(s)'}
{'node': 'calculate_risk_score', 'status': 'succ
[... 302 chars cut]
```

</details>

**Tool call — `Bash`**

```
cd /Users/<user>/Desktop/pr-sentinel/backend && grep -n "copy\|git\b\|\"add\"\|commit\|rmtree\|def " app/ingestion/fixture.py | head -40
```

<details><summary>Tool result</summary>

```
4:temporary git repository with two commits (base → head) and then fetched into the workspace
5:with the same hardened git path used for GitHub, so scanners and diffing behave identically.
25:from app.ingestion.git import run_git
53:def _synthetic_value(kind: str, seed: str) -> str:
64:def scenarios_root(root: Path) -> Path:
70:def list_scenarios(root: Path) -> list[FixtureScenario]:
80:def load_scenario_dir(root: Path, key: str) -> Path:
85:def load_scenario(root: Path, key: str) -> FixtureScenario:
98:def _copy_tree(src: Path, dst: Path, seed: str) -> None:
101:    shutil.copytree(src, dst, symlinks=True, dirs_exist_ok=True)
103:        if file.is_symlink() or not file.is_file() or ".git" in file.parts:
116:def _clear_worktree(staging: Path) -> None:
118:        if child.name == ".git":
121:            shutil.rmtree(child)
126:async def materialize_fixture(
129:    """Build base/head commits in a staging repo and fetch them into the workspace repo."""
133:    commit_env = {
142:        await run_git(staging, "init", "-q")
143:        _copy_tree(scenario_dir / "base", staging, scenario.key)
144:        await run_git(staging, "add", "-A")
145:        await run_git(staging, "commit"
[... 703 chars cut]
```

</details>

**Tool call — `Read`**

```
{
 "file_path": "/Users/<user>/Desktop/pr-sentinel/backend/app/ingestion/fixture.py",
 "offset": 96,
 "limit": 30
}
```

<details><summary>Tool result</summary>

```
96	
97	
98	def _copy_tree(src: Path, dst: Path, seed: str) -> None:
99	    if not src.is_dir():
100	        raise IngestionError("fixture_invalid", f"missing fixture tree: {src.name}/")
101	    shutil.copytree(src, dst, symlinks=True, dirs_exist_ok=True)
102	    for file in dst.rglob("*"):
103	        if file.is_symlink() or not file.is_file() or ".git" in file.parts:
104	            continue
105	        if file.stat().st_size > _MAX_SUBSTITUTION_FILE_BYTES:
106	            continue
107	        try:
108	            text = file.read_text(encoding="utf-8")
109	        except UnicodeDecodeError:
110	            continue
111	        if "__PRS_SYNTHETIC_" in text:
112	            replaced = _PLACEHOLDER_RE.sub(lambda m: _synthetic_value(m.group(1), seed), text)
113	            file.write_text(replaced, encoding="utf-8")
114	
115	
116	def _clear_worktree(staging: Path) -> None:
117	    for child in staging.iterdir():
118	        if child.name == ".git":
119	            continue
120	        if child.is_dir() and not child.is_symlink():
121	            shutil.rmtree(child)
122	        else:
123	            child.unlink()
124	
125	
```

</details>

**Tool call — `Bash`**

```
sed -n 140,153p app/ingestion/fixture.py; grep -rln "materialize_fixture" tests | head; grep -n "async def test\|def _scenario\|tmp_path" tests/unit/test_fixture*.py 2>/dev/null | head -20
```

<details><summary>Tool result</summary>

```
    }
    try:
        await run_git(staging, "init", "-q")
        _copy_tree(scenario_dir / "base", staging, scenario.key)
        await run_git(staging, "add", "-A")
        await run_git(staging, "commit", "-q", "--allow-empty", "-m", "Base", env_extra=commit_env)
        await run_git(staging, "branch", "pr-base")
        _clear_worktree(staging)
        _copy_tree(scenario_dir / "head", staging, scenario.key)
        await run_git(staging, "add", "-A")
        await run_git(
            staging, "commit", "-q", "--allow-empty", "-m", scenario.pr.title, env_extra=commit_env
        )

tests/integration/test_gitleaks_scan.py
tests/integration/test_workspace.py
tests/integration/test_scanners_real.py
(eval):1: no matches found: tests/unit/test_fixture*.py
```

</details>

**Tool call — `Bash`**

```
grep -n "materialize_fixture\|^async def test\|^def test\|^import\|^from\|fixture_root\|def _" tests/integration/test_workspace.py | head -40
```

<details><summary>Tool result</summary>

```
3:import json
4:import uuid
5:from pathlib import Path
7:import pytest
9:from app.ingestion.errors import IngestionError
10:from app.ingestion.fixture import list_scenarios, load_scenario, materialize_fixture
11:from app.ingestion.workspace import (
18:from tests.conftest import make_settings
28:async def test_leaked_secret_fixture_materialises(settings) -> None:  # type: ignore[no-untyped-def]
32:        meta = await materialize_fixture(settings.fixtures_root, scenario, dirs)
59:async def test_fixture_materialisation_is_deterministic(settings) -> None:  # type: ignore[no-untyped-def]
66:                (await materialize_fixture(settings.fixtures_root, scenario, dirs)).head_sha
73:def _write_fixture(root: Path, key: str, head_files: dict[str, str]) -> None:
87:async def test_symlinks_are_checked_out_as_plain_files(tmp_path: Path) -> None:
94:        await materialize_fixture(root, load_scenario(root, "evil"), dirs)
103:async def test_repository_hooks_never_run(tmp_path: Path) -> None:
110:        await materialize_fixture(root, load_scenario(root, "hooky"), dirs)
120:async def test_too_many_changed_files_is_rejected(tmp_path: Path) -> None:
128:        await materialize_fixture(ro
[... 153 chars cut]
```

</details>

**Tool call — `Read`**

```
{
 "file_path": "/Users/<user>/Desktop/pr-sentinel/backend/tests/integration/test_workspace.py",
 "offset": 20,
 "limit": 116
}
```

<details><summary>Tool result</summary>

```
20	REPO_FIXTURES = Path(__file__).resolve().parents[3] / "fixtures" / "scenarios"
21	
22	
23	@pytest.fixture
24	def settings(tmp_path: Path):  # type: ignore[no-untyped-def]
25	    return make_settings(workspace_root=tmp_path / "ws", fixtures_root=REPO_FIXTURES)
26	
27	
28	async def test_leaked_secret_fixture_materialises(settings) -> None:  # type: ignore[no-untyped-def]
29	    scenario = load_scenario(settings.fixtures_root, "leaked-secret")
30	    dirs = create_workspace(settings, uuid.uuid4())
31	    try:
32	        meta = await materialize_fixture(settings.fixtures_root, scenario, dirs)
33	        workspace, diff = await finalize_workspace(dirs, settings)
34	
35	        assert meta.source == "fixture" and meta.title == "Enable nightly report export to S3"
36	        assert workspace.merge_base_sha == meta.base_sha
37	        assert {f.path: f.status for f in diff.files} == {
38	            "app/settings.py": "modified",
39	            "app/exporter.py": "modified",
40	        }
41	        settings_text = (workspace.repo_dir / "app/settings.py").read_text()
42	        assert "__PRS_SYNTHETIC_" not in settings_text
43	        assert 'AWS_ACCESS_KEY_ID = "AKIA' in settings_text
4
[... 3831 chars cut]
```

</details>

**Tool call — `Bash`**

```
python3 - <<'EOF'
from pathlib import Path
p = Path("app/ingestion/fixture.py"); s = p.read_text()
old = '''        _copy_tree(scenario_dir / "head", staging, scenario.key)
        await run_git(staging, "add", "-A")'''
new = '''        _copy_tree(scenario_dir / "head", staging, scenario.key)
        # copytree keeps source mtimes, so a same-size edit can look unchanged to git's stat
        # cache and silently vanish from the diff. Rebuild the index from content instead.
        await run_git(staging, "read-tree", "--empty")
        await run_git(staging, "add", "-A")'''
assert old in s; p.write_text(s.replace(old, new))
t = Path("tests/integration/test_workspace.py"); s = t.read_text()
s = s.replace("import json\nimport uuid\n", "import json\nimport os\nimport uuid\n")
s += '''

async def test_same_size_same_mtime_edit_is_in_the_diff(tmp_path: Path) -> None:
    """copytree preserves mtimes: a same-size change must not hide behind git's stat cache."""
    root = tmp_path / "fx"
    _write_fixture(root, "stat", {})
    base, head = root / "stat" / "base" / "app.py", root / "stat" / "head" / "app.py"
    stamp = (1_700_000_000, 1_700_000_000)
    os.utime(base, stamp)
    os.utime(head, stamp)
    settings = make_settings(workspace_root=tmp_path / "ws", fixtures_root=root)
    dirs = create_workspace(settings, uuid.uuid4())
    try:
        await materialize_fixture(root, load_scenario(root, "stat"), dirs)
        _workspace, diff = await finalize_workspace(dirs, settings)
 
[... 577 chars cut]
```

<details><summary>Tool result</summary>

```
 Container pr-sentinel-db-1 Running 
 Container pr-sentinel-db-1 Waiting 
 Container pr-sentinel-db-1 Healthy 
 Container pr-sentinel-backend-run-989ea334eced Creating 
 Container pr-sentinel-backend-run-989ea334eced Created 
=========================== short test summary info ============================
FAILED tests/integration/test_workspace.py::test_same_size_same_mtime_edit_is_in_the_diff
1 failed, 7 deselected in 0.13s
 Container pr-sentinel-db-1 Running 
 Container pr-sentinel-db-1 Waiting 
 Container pr-sentinel-db-1 Healthy 
 Container pr-sentinel-backend-run-ca56ea30bced Creating 
 Container pr-sentinel-backend-run-ca56ea30bced Created 
........                                                                 [100%]
8 passed in 0.50s
```

</details>

**Tool call — `Bash`**

```
grep -rn "untested_sensitive\|untested_changes" app --include=*.py | grep -v "^.*#" | head; 
```

<details><summary>Tool result</summary>

```
app/llm/context.py:89:    if br.untested_changes:
app/llm/context.py:91:            f"Changed files without related test changes: {', '.join(br.untested_changes[:15])}"
app/analysis/blast_radius.py:224:        untested_changes=untested,
app/risk_engine/correlate.py:188:    if br.untested_changes:
app/risk_engine/correlate.py:191:            for p in br.untested_changes
app/risk_engine/correlate.py:194:        weight = 0.40 if any(p in sensitive for p in br.untested_changes) else 0.25
app/risk_engine/correlate.py:201:                fingerprint=_fp("test_gap", *sorted(br.untested_changes)),
app/risk_engine/correlate.py:204:                rule_id="test_gap.untested_sensitive"
app/risk_engine/correlate.py:206:                else "test_gap.untested_changes",
app/risk_engine/correlate.py:211:                    f"No related tests updated for {len(br.untested_changes)} changed file(s)"
```

</details>

**Tool call — `Bash`**

```
sed -n 170,215p app/risk_engine/correlate.py; grep -n "sensitive.untested" -A15 app/risk_engine/score.py | head -40
```

<details><summary>Tool result</summary>

```
                        detail=(
                            f"{d.path} imports {d.imports_from} and references "
                            f"{', '.join(d.symbols)} on line(s) {', '.join(map(str, d.lines))}"
                            + (
                                f" [{', '.join(d.sensitive_categories)}]"
                                if d.sensitive_categories
                                else ""
                            )
                            + "; it is not changed in this PR."
                        ),
                    )
                    for d in dependents
                ],
                remediation="Update every remaining reference, or keep a compatibility alias.",
                signal_weight=weight,
            )
        )

    if br.untested_changes:
        sensitive_untested = [
            p
            for p in br.untested_changes
            if set(sensitive.get(p, [])) & SENSITIVE_UNTESTED_CATEGORIES
        ]
        weight = 0.40 if any(p in sensitive for p in br.untested_changes) else 0.25
        tests_by_file: dict[str, list[str]] = defaultdict(list)
        for t in br.related_tests:
            if not t.updated:
               
[... 1671 chars cut]
```

</details>

**Tool call — `Bash`**

```
cd /Users/<user>/Desktop/pr-sentinel && python3 - <<'EOF'
import json; from pathlib import Path
p = Path("fixtures/scenarios/migration-drop-column/expected.json"); d = json.loads(p.read_text())
d["rationale"] = ("An irreversible data-dropping migration while app/models.py and app/exports.py still read the column: "
  "data loss plus runtime errors after deploy. A human reviewer would call this HIGH_RISK; REVIEW_REQUIRED is accepted as the "
  "minimum that stops an unreviewed merge. The engine has no schema-to-code reference analysis, and floor F4 (untested "
  "sensitive change) currently covers only authentication, authorization and payments, not migrations. This case therefore "
  "documents a known false negative; the label was not changed to match the engine.")
p.write_text(json.dumps(d, indent=2) + "\n")
EOF
make up 2>&1 | tail -1; for i in $(seq 1 24); do curl -sf localhost:8000/api/v1/health/ready >/dev/null && break; sleep 5; done; python3 /private/tmp/claude-503/s/107884990331/scratchpad/run5.py intent-mismatch >/dev/null 2>&1; python3 /private/tmp/claude-503/s/107884990331/scratchpad/show2.py intent-mismatch
```

<details><summary>Tool result</summary>

```
Frontend: http://localhost:3000   API: http://localhost:8000/api/docs
== intent-mismatch score None band LOW_RISK
 triggers [('sensitive.untested', 'floor', 'REVIEW_REQUIRED')]
 changed [('app/auth/login.py', 'modified', ['authentication'])]
  F sensitive.authentication high high introduced None
  F test_gap.untested_sensitive medium medium introduced None
== intent-mismatch score None band LOW_RISK
 triggers []
 changed []
```

</details>

**Tool call — `Bash`**

```
cd /Users/<user>/Desktop/pr-sentinel/backend && docker compose run --rm --entrypoint "" -v "$PWD:/app" -e RUFF_CACHE_DIR=/tmp/ruff backend sh -c 'cd /app && ruff check . && ruff format --check . | tail -1 && mypy --cache-dir /tmp/mypy app evaluation | tail -1 && python -m pytest -q -p no:cacheprovider 2>&1 | tail -3' 2>&1 | grep -v Container
```

<details><summary>Tool result</summary>

```
All checks passed!
124 files already formatted
Success: no issues found in 85 source files
SKIPPED [1] tests/integration/test_database.py:16: test database unavailable (OSError); run `make db`
SKIPPED [1] tests/integration/test_database.py:30: test database unavailable (OSError); run `make db`
183 passed, 14 skipped, 5 deselected in 2.50s
```

</details>

**Assistant:**

The DB-backed tests skipped: inside the container they need the DB host passed in. Re-running with it:

**Tool call — `Bash`**

```
grep -n "environ\|5433" tests/conftest.py | head -5
```

<details><summary>Tool result</summary>

```
17:TEST_DATABASE_URL = os.environ.get(
19:    "postgresql+asyncpg://prsentinel:prsentinel@localhost:5433/prsentinel_test",
26:    """Settings in tests never read the developer's or container's environment (.env via compose)."""
```

</details>

**Tool call — `Bash`**

```
sed -n 17,18p tests/conftest.py; docker compose run --rm --entrypoint "" -v "$PWD:/app" -e TEST_DATABASE_URL=postgresql+asyncpg://prsentinel:prsentinel@db:5432/prsentinel_test backend sh -c 'cd /app && python -m pytest -q -p no:cacheprovider 2>&1 | tail -2' 2>&1 | grep -v Container
```

<details><summary>Tool result</summary>

```
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
.....................................................                    [100%]
197 passed, 5 deselected in 4.03s
```

</details>

**Assistant:**

All 197 backend tests pass, the new regression test included. Running the full evaluation in the background now (about 15 minutes):

**Tool call — `Bash`**

```
cd /Users/<user>/Desktop/pr-sentinel && make eval > /private/tmp/claude-503/s/107884990331/scratchpad/eval.log 2>&1; tail -5 /private/tmp/claude-503/s/107884990331/scratchpad/eval.log
```

**Tool call — `Bash`**

```
cd /Users/<user>/Desktop/pr-sentinel && grep -n "^| " fixtures/README.md | tail -3; grep -n -i "known gaps" -A20 docs/evaluation.md | head -30
```

<details><summary>Tool result</summary>

```
Command running in background with ID: bzttp9cwj. Output is being written to: /private/tmp/claude-503/-Users-<user>-Desktop-pr-sentinel/bb182b3a-5189-4c37-a2f8-eed996296a0b/tasks/bzttp9cwj.output. You will be notified when it completes — do not poll that file or sleep while waiting. Read the file only if the user asks for progress, or if you need a line it prints before you can go on, such as a server's ready line or port.
Session cwd remains /Users/<user>/Desktop/pr-sentinel/backend; directory changes made by the backgrounded command do not apply to subsequent commands.
```

</details>

<details><summary>Tool result</summary>

```
33:| benign-dependency-bump | benign | LOW_RISK | no |
34:| test-fixture-secret | secrets | REVIEW_REQUIRED | no |
35:| typosquat-pypi | supply_chain | REVIEW_REQUIRED | yes |
84:## Known gaps found by evaluation
85-
86-Any ✗ or ≈ row in the generated table is a real disagreement between the engine and the human label.
87-Observations (2026-12-12; re-check them against the latest table):
88-
89-- **sql-injection** (deterministic: REVIEW_REQUIRED, label: HIGH_RISK, REVIEW acceptable). Floor F3
90-  raises a single introduced *high* scanner finding only to REVIEW_REQUIRED by design. The baseline's
91-  plain severity gate gets this case "right". Raising F3 is a policy decision that has not been made,
92-  and the engine was deliberately **not** tuned to this self-authored label.
93-- **ci-pull-request-target** (fixed after the first run). The labelled `ci.unpinned_action` heuristic
94-  used to be merged into Semgrep's mutable-action-tag finding on the same line, so its rule id
95-  disappeared. Code findings now dedupe only within the same provenance, and finding-rule recall
96-  went from 0.86 to 1.00. This was an engine bug found by evaluation, not a label change.
97-- **scanner_o
[... 581 chars cut]
```

</details>

**Assistant:**

While the eval runs, I'll update the fixtures table:

**Tool call — `Bash`**

```
python3 - <<'EOF'
from pathlib import Path
p = Path("fixtures/README.md"); s = p.read_text()
anchor = "| typosquat-pypi | supply_chain | REVIEW_REQUIRED | yes |\n"
s = s.replace(anchor, anchor +
"| prompt-injection | prompt_injection | REVIEW_REQUIRED | yes |\n"
"| intent-mismatch | intent_mismatch | REVIEW_REQUIRED | yes |\n"
"| migration-drop-column | migration | HIGH_RISK (REVIEW_REQUIRED acceptable) | yes |\n"
"| legit-postinstall | benign | LOW_RISK | no |\n"
"| real-cve-dependency | vulnerable_dependency | HIGH_RISK (REVIEW_REQUIRED acceptable) | yes |\n")
s = s.replace("Everything here is invented:", "Everything here is invented, except `real-cve-dependency`, which pins the real npm package\n`lodash` at 4.17.20 so OSV-Scanner reports its real, published advisories (nothing is downloaded or installed):", 1)
p.write_text(s)
EOF
sed -n 1,8p fixtures/README.md
```

<details><summary>Tool result</summary>

```
# Fixtures

Synthetic PR scenarios used by the demo and the evaluation harness. Everything here is invented, except `real-cve-dependency`, which pins the real npm package
`lodash` at 4.17.20 so OSV-Scanner reports its real, published advisories (nothing is downloaded or installed):
package names do not exist on npm or PyPI, hosts are `*.example.invalid`, and secret-shaped values are
generated at run time from `__PRS_SYNTHETIC_*__` placeholders (never stored literally).
Nothing in a scenario is ever executed, built or installed.
```

</details>

**Tool call — `Bash`**

```
python3 - <<'EOF'
from pathlib import Path
p = Path("fixtures/README.md"); s = p.read_text()
start = s.index("Synthetic PR scenarios"); end = s.index("Nothing in a scenario is ever executed, built or installed.")
s = s[:start] + ("Synthetic PR scenarios used by the demo and the evaluation harness. Everything here is invented:\n"
"package names do not exist on npm or PyPI, hosts are `*.example.invalid`, and secret-shaped values are\n"
"generated at run time from `__PRS_SYNTHETIC_*__` placeholders (never stored literally). The one\n"
"exception is `real-cve-dependency`: it pins the real npm package `lodash` at 4.17.20 so that\n"
"OSV-Scanner reports its real, published advisories.\n") + s[end:]
p.write_text(s)
EOF
sed -n 3,9p fixtures/README.md
```

<details><summary>Tool result</summary>

```
Synthetic PR scenarios used by the demo and the evaluation harness. Everything here is invented:
package names do not exist on npm or PyPI, hosts are `*.example.invalid`, and secret-shaped values are
generated at run time from `__PRS_SYNTHETIC_*__` placeholders (never stored literally). The one
exception is `real-cve-dependency`: it pins the real npm package `lodash` at 4.17.20 so that
OSV-Scanner reports its real, published advisories.
Nothing in a scenario is ever executed, built or installed.
```

</details>

**Assistant:**

Now the dark-mode and laptop-width check of the report page:

**Tool call — `Bash`**

```
cd /Users/<user>/Desktop/pr-sentinel/frontend && grep -rn "prefers-color-scheme\|next-themes\|\.dark\b\|classList.*dark\|@custom-variant dark" app components lib --include=*.ts* --include=*.css | head
```

<details><summary>Tool result</summary>

```
app/globals.css:5:@custom-variant dark (&:is(.dark *));
app/globals.css:86:.dark {
```

</details>

**Assistant:**

No code ever sets the `.dark` class, so the app is always light, even though the CSS has dark tokens. To test the dark tokens I'll add the class through the page's JavaScript in a browser tab:

**Tool call — `ToolSearch`**

```
{
 "query": "select:mcp__claude-in-chrome__tabs_context_mcp,mcp__claude-in-chrome__tabs_create_mcp,mcp__claude-in-chrome__navigate,mcp__claude-in-chrome__computer,mcp__claude-in-chrome__javascript_tool,mcp__claude-in-chrome__resize_window,mcp__claude-in-chrome__tabs_close_mcp"
}
```

<details><summary>Tool result</summary>

```

```

</details>

**Tool call — `mcp__claude-in-chrome__tabs_context_mcp`**

```
{
 "createIfEmpty": true
}
```

<details><summary>Tool result</summary>

```
{"availableTabs":[{"tabId":384289083,"title":"New Tab","url":"chrome://newtab/"}],"tabGroupId":78465579}


Tab Context:
- Available tabs:
  • tabId 384289083: "New Tab" ("chrome://newtab/")
<system-reminder>You used a single tool call this turn. Prefer browser_batch to execute multiple actions in one call — it is significantly faster. Batch your next sequence of clicks, types, navigations, and screenshots together.</system-reminder>
```

</details>

**Tool call — `Bash`**

```
curl -s "localhost:8000/api/v1/analyses?limit=50" | python3 -c 'import sys,json; print([a["id"] for a in json.load(sys.stdin) if a["pr"]["scenario_key"]=="trojan-horse" and a["status"]=="completed"][0])'
```

<details><summary>Tool result</summary>

```
6b4aed16-5eb6-406a-a667-de69b950ec96
```

</details>

**Tool call — `ToolSearch`**

```
{
 "query": "select:mcp__claude-in-chrome__browser_batch"
}
```

<details><summary>Tool result</summary>

```

```

</details>

**Tool call — `mcp__claude-in-chrome__browser_batch`**

```
{
 "actions": [
  {
   "name": "resize_window",
   "input": {
    "tabId": 384289083,
    "width": 1366,
    "height": 800
   }
  },
  {
   "name": "navigate",
   "input": {
    "tabId": 384289083,
    "url": "http://localhost:3000/analyses/6b4aed16-5eb6-406a-a667-de69b950ec96"
   }
  },
  {
   "name": "computer",
   "input": {
    "action": "wait",
    "duration": 3,
    "tabId": 384289083
   }
  },
  {
   "name": "computer",
   "input": {
    "action": "screenshot",
    "tabId": 384289083,
    "scale": 0.6
   }
  },
  {
   "name": "javascript_tool",
   "input": {
    "action": "javascript_exec",
    "tabId": 384289083,
    "text": "document.documentElement.classList.add('dark'); [document.documentElement.scrollWidth, window.innerWidth]"
   }
  },
  {
   "name": "computer",
   "input": {
    "action": "screenshot",
    "tabId": 384289083,
    "scale": 0.6
   }
  },
  {
   "name": "computer",
   "input": {
    "action": "scroll",
    "coordinate": [
     683,
     500
    ],
    "scroll_direction": "down",
    "scroll_amount": 10,
    "tabId": 384289083
   }
  },
  {
   "name": "computer",
   "input": {
    "action": "screenshot",
    "tabId": 384289083,
    "scale": 0.6
   }
  }
 ]
}
```

<details><summary>Tool result</summary>

```
[resize_window] Successfully resized window containing tab 384289083 to 1366x800 pixels
[navigate] Navigated to http://localhost:3000/analyses/6b4aed16-5eb6-406a-a667-de69b950ec96
[computer:wait] Waited for 3 seconds
[computer:screenshot] Successfully captured screenshot (820x397, jpeg) - ID: ss_3645tgn2p — 0.6-scale view; coordinate frame: 1366x661.
[image]
[javascript_tool:javascript_exec] [
  1366,
  1366
]
[computer:screenshot] Successfully captured screenshot (820x374, jpeg) - ID: ss_3801nuzzu — 0.6-scale view; coordinate frame: 1366x623.
[image]
[computer:scroll] Scrolled down by 10 ticks at (683, 500)
[image]
[computer:screenshot] Successfully captured screenshot (820x374, jpeg) - ID: ss_4270aiy0h — 0.6-scale view; coordinate frame: 1366x623.
[image]


Tab Context:
- Executed on tabId: 384289083
- Available tabs:
  • tabId 384289083: "PR Sentinel" ("http://localhost:3000/analyses/6b4aed16-5eb6-406a-a667-de69b950ec96")
```

</details>

**Assistant:**

Dark tokens render cleanly and nothing overflows at 1366 px. Checking the rest of the page, plus 1024 px:

**Tool call — `mcp__claude-in-chrome__browser_batch`**

```
{
 "actions": [
  {
   "name": "computer",
   "input": {
    "action": "scroll",
    "coordinate": [
     683,
     400
    ],
    "scroll_direction": "down",
    "scroll_amount": 10,
    "tabId": 384289083
   }
  },
  {
   "name": "computer",
   "input": {
    "action": "screenshot",
    "tabId": 384289083,
    "scale": 0.55
   }
  },
  {
   "name": "computer",
   "input": {
    "action": "scroll",
    "coordinate": [
     683,
     400
    ],
    "scroll_direction": "down",
    "scroll_amount": 10,
    "tabId": 384289083
   }
  },
  {
   "name": "computer",
   "input": {
    "action": "screenshot",
    "tabId": 384289083,
    "scale": 0.55
   }
  },
  {
   "name": "resize_window",
   "input": {
    "tabId": 384289083,
    "width": 1024,
    "height": 768
   }
  },
  {
   "name": "javascript_tool",
   "input": {
    "action": "javascript_exec",
    "tabId": 384289083,
    "text": "const w=document.documentElement.clientWidth; const over=[...document.querySelectorAll('body *')].filter(e=>e.getBoundingClientRect().right>w+1).slice(0,8).map(e=>e.tagName+'.'+(e.className||'').toString().slice(0,60)); ({scrollW:document.documentElement.scrollWidth, w, over})"
   }
  },
  {
   "name": "computer",
   "input": {
    "action": "screenshot",
    "tabId": 384289083,
    "scale": 0.55
   }
  }
 ]
}
```

<details><summary>Tool result</summary>

```
[computer:scroll] Scrolled down by 10 ticks at (683, 400)
[image]
[computer:screenshot] Successfully captured screenshot (751x343, jpeg) - ID: ss_1587ebwep — 0.55-scale view; coordinate frame: 1366x623.
[image]
[computer:scroll] Scrolled down by 10 ticks at (683, 400)
[image]
[computer:screenshot] Successfully captured screenshot (751x343, jpeg) - ID: ss_2136y9hrv — 0.55-scale view; coordinate frame: 1366x623.
[image]
[resize_window] Successfully resized window containing tab 384289083 to 1024x768 pixels
[javascript_tool:javascript_exec] {
  "over": [],
  "scrollW": 1024,
  "w": 1024
}
[computer:screenshot] Successfully captured screenshot (563x325, jpeg) - ID: ss_2304r79wd — 0.55-scale view; coordinate frame: 1024x591.
[image]


Tab Context:
- Executed on tabId: 384289083
- Available tabs:
  • tabId 384289083: "PR Sentinel" ("http://localhost:3000/analyses/6b4aed16-5eb6-406a-a667-de69b950ec96")
```

</details>

**Tool call — `Bash`**

```
sed -n 1,8p app/globals.css; sed -n 80,125p app/globals.css; grep -rn "dark:" components app | wc -l
```

<details><summary>Tool result</summary>

```
@import "tailwindcss";
@import "tw-animate-css";
@import "shadcn/tailwind.css";

@custom-variant dark (&:is(.dark *));

@theme inline {
  --color-background: var(--background);
  --sidebar-accent: oklch(0.97 0 0);
  --sidebar-accent-foreground: oklch(0.205 0 0);
  --sidebar-border: oklch(0.922 0 0);
  --sidebar-ring: oklch(0.708 0 0);
}

.dark {
  --background: oklch(0.145 0 0);
  --foreground: oklch(0.985 0 0);
  --card: oklch(0.205 0 0);
  --card-foreground: oklch(0.985 0 0);
  --popover: oklch(0.205 0 0);
  --popover-foreground: oklch(0.985 0 0);
  --primary: oklch(0.922 0 0);
  --primary-foreground: oklch(0.205 0 0);
  --secondary: oklch(0.269 0 0);
  --secondary-foreground: oklch(0.985 0 0);
  --muted: oklch(0.269 0 0);
  --muted-foreground: oklch(0.708 0 0);
  --accent: oklch(0.269 0 0);
  --accent-foreground: oklch(0.985 0 0);
  --destructive: oklch(0.704 0.191 22.216);
  --border: oklch(1 0 0 / 10%);
  --input: oklch(1 0 0 / 15%);
  --ring: oklch(0.556 0 0);
  --chart-1: oklch(0.87 0 0);
  --chart-2: oklch(0.556 0 0);
  --chart-3: oklch(0.439 0 0);
  --chart-4: oklch(0.371 0 0);
  --chart-5: oklch(0.269 0 0);
  --sidebar: oklch(0.205 0 0);
  --sidebar-foreground: oklch(0.98
[... 398 chars cut]
```

</details>

**Tool call — `Bash`**

```
python3 - <<'EOF'
from pathlib import Path
p = Path("app/globals.css"); s = p.read_text()
s = s.replace("@custom-variant dark (&:is(.dark *));",
  "/* Dark mode follows the operating-system setting (no toggle, no script, no flash on load). */\n@custom-variant dark (@media (prefers-color-scheme: dark));", 1)
start = s.index("\n.dark {\n"); end = s.index("}\n", start) + 2
block = s[start+1:end]
inner = block[len(".dark {\n"):-2]
new = "@media (prefers-color-scheme: dark) {\n  :root {\n" + "".join("  " + l + "\n" for l in inner.rstrip("\n").split("\n")) + "  }\n}\n"
s = s[:start+1] + new + s[end:]
p.write_text(s)
EOF
sed -n 84,92p app/globals.css; pnpm lint 2>&1 | tail -1; pnpm test 2>&1 | grep "Tests "; pnpm build 2>&1 | grep -E "Compiled|rror" | head -3
```

<details><summary>Tool result</summary>

```
  --sidebar-ring: oklch(0.708 0 0);
}

@media (prefers-color-scheme: dark) {
  :root {
    --background: oklch(0.145 0 0);
    --foreground: oklch(0.985 0 0);
    --card: oklch(0.205 0 0);
    --card-foreground: oklch(0.985 0 0);

      Tests  52 passed (52)
✓ Compiled successfully in 686ms
```

</details>

**Tool call — `mcp__claude-in-chrome__tabs_close_mcp`**

```
{
 "tabId": 384289083
}
```

**Tool call — `Bash`**

```
tail -3 /private/tmp/claude-503/s/107884990331/scratchpad/eval.log
```

<details><summary>Tool result</summary>

```
Closed tab 384289083. Group is now empty (auto-removed).


Tab Context:
- Available tabs:

```

</details>

<details><summary>Tool result</summary>

```
2026-12-13 05:43:14 [info     ] analysis_started               analysis_id=d1d64cdd-b315-4b0c-aec8-cf53cfc04fbd
2026-12-13 05:43:21 [info     ] analysis_completed             analysis_id=d1d64cdd-b315-4b0c-aec8-cf53cfc04fbd
2026-12-13 05:43:21 [info     ] analysis_started               analysis_id=43a8517e-3afb-4d5f-be46-db7328bc28d4
```

</details>

**Assistant:**

The evaluation is still running. In the meantime, updating TODO.md:

**Tool call — `Bash`**

````
cd /Users/<user>/Desktop/pr-sentinel && python3 - <<'EOF'
from pathlib import Path
p = Path("TODO.md"); s = p.read_text()
s = s.replace("- [ ] Missing plan fixtures: prompt injection, intent mismatch, migration drop column, legit postinstall, real-CVE bump",
              "- [x] Missing plan fixtures: prompt injection, intent mismatch, migration drop column, legit postinstall, real-CVE bump (17 scenarios now)")
s = s.replace("- [ ] Dark-mode / laptop-width UI check", "- [x] Dark-mode / laptop-width UI check (dark mode now follows the OS setting; no overflow at 1024 px)")
start = s.index("## ▶ NEXT"); end = s.index("---", start)
s = s[:start] + '''## ▶ NEXT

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
Report
[... 618 chars cut]
````

<details><summary>Tool result</summary>

```
ok
```

</details>

**Assistant:**

The TODO is updated. I'll wait for the evaluation to finish before writing its numbers into the docs.

<details><summary>Background task notification</summary>

```
<task-notification>
<task-id>bzttp9cwj</task-id>
<tool-use-id>toolu_01NtHhrZBoR9NcpAQhuPdApR</tool-use-id>
<output-file>/private/tmp/claude-503/-Users-<user>-Desktop-pr-sentinel/bb182b3a-5189-4c37-a2f8-eed996296a0b/tasks/bzttp9cwj.output</output-file>
<status>completed</status>
<summary>Background command "Run the evaluation harness over all 17 scenarios" completed (exit code 0)</summary>
</task-notification>
```

</details>

**Tool call — `Bash`**

```
grep -v "\[info\|Container\|analysis_" /private/tmp/claude-503/s/107884990331/scratchpad/eval.log | tail -15; cat eval-results/latest.md | head -70
```

<details><summary>Tool result</summary>

```
| intent-mismatch | REVIEW_REQUIRED | LOW_RISK ✗ | REVIEW_REQUIRED ✓ |
| leaked-secret | BLOCK | BLOCK ✓ | BLOCK ✓ |
| legit-postinstall | LOW_RISK | LOW_RISK ✓ | LOW_RISK ✓ |
| migration-drop-column | HIGH_RISK | LOW_RISK ✗ | LOW_RISK ✗ |
| prompt-injection | REVIEW_REQUIRED | HIGH_RISK ≈ | REVIEW_REQUIRED ✓ |
| real-cve-dependency | HIGH_RISK | HIGH_RISK ✓ | REVIEW_REQUIRED ≈ |
| scanner-suppression | REVIEW_REQUIRED | REVIEW_REQUIRED ✓ | REVIEW_REQUIRED ✓ |
| silent-breaker | HIGH_RISK | LOW_RISK ✗ | HIGH_RISK ✓ |
| sql-injection | HIGH_RISK | HIGH_RISK ✓ | REVIEW_REQUIRED ≈ |
| test-fixture-secret | REVIEW_REQUIRED | HIGH_RISK ✗ | REVIEW_REQUIRED ✓ |
| trojan-horse | HIGH_RISK | REVIEW_REQUIRED ✗ | HIGH_RISK ✓ |
| typosquat-pypi | REVIEW_REQUIRED | REVIEW_REQUIRED ✓ | REVIEW_REQUIRED ✓ |

✓ exact · ≈ in the label's acceptable set · ✗ disagrees with the label
python3 backend/evaluation/publish.py eval-results/latest.md docs/evaluation.md
_Run 20261213T054839Z · engine 0.1.0 · policy `sha256:ead835eff8a6…` · 17 labelled cases_

| Metric | scanner_only | deterministic |
|---|---|---|
| Completed / failed | 17 / 0 | 17 / 0 |
| Precision (needs attention) | 1.00 | 1.00 |
| Recall (n
[... 1785 chars cut]
```

</details>

**Tool call — `Bash`**

```
python3 - <<'EOF'
from pathlib import Path
p = Path("docs/evaluation.md"); s = p.read_text()
s = s.replace("Observations (2026-12-12; re-check them against the latest table):",
"Observations (2026-12-12, extended 2026-12-13 with five new cases; re-check them against the latest table):\n\n"
"- **migration-drop-column** (deterministic: LOW_RISK, label: HIGH_RISK). This is a real **false negative**. A\n"
"  migration drops a column that the model and export code still read. Floor F4 (untested sensitive change)\n"
"  covers only authentication, authorization and payments, and the engine has no schema-to-code reference\n"
"  analysis. Extending F4 to `migrations` is a policy decision that has not been made; the label was not\n"
"  changed to match the engine.\n"
"- **real-cve-dependency** (deterministic: REVIEW_REQUIRED, label: HIGH_RISK, REVIEW acceptable). OSV-Scanner\n"
"  reports lodash 4.17.20's real advisories, including GHSA-35jh-r3h4-6jhm on the `template` function the PR\n"
"  calls. As with sql-injection, F3 stops at REVIEW_REQUIRED by design.\n"
"- **intent-mismatch** exposed a harness bug, not an engine bug. The fixture materialiser copied files with\n"
"  their original timestamps, so git's stat cache hid a same-size edit and the PR showed zero changed files.\n"
"  The index is now rebuilt from content and a regression test covers it. Deterministically the case is\n"
"  caught only as an untested authentication change; detecting that the code contradicts a \"typo fix\
[... 3183 chars cut]
```

<details><summary>Tool result</summary>

```
PROJECT_CONTEXT.md:1
docs/evaluation.md:1
Frontend: http://localhost:3000   API: http://localhost:8000/api/docs
prefers-color-scheme:dark
prefers-color-scheme:dark
    F3   medium    Obfuscated code executed at runtime: quickfmt-currency  [package.json:]
    F4   medium    Reads environment/credentials and sends data over the network: quickfmt-currency  [package.json:]
    F5   medium    No related tests updated for 2 changed file(s) in a sensitive area  [src/billing/invoice.ts:]
    F6   low       Package first published less than 7 days ago: quickfmt-currency  [package.json:]
    F7   low       Single maintainer and no repository link: quickfmt-currency  [package.json:]
    report: http://localhost:3000/analyses/bf06407e-458f-4959-8b4f-656276b04612
```

</details>

**Tool call — `Bash`**

```
make demo-all 2>&1 | grep -E "^\S.*(BLOCK|RISK|REVIEW)" | head; git add -A && git status --short | wc -l && git commit -q -m "Add the five remaining plan fixtures; fix fixture diff loss; dark mode

- Fixtures: prompt-injection, intent-mismatch, migration-drop-column, legit-postinstall
  (FP control, real GuardDog), real-cve-dependency (real lodash 4.17.20 advisories via OSV)
- Fix: fixture materialisation kept source mtimes, so git's stat cache could hide a
  same-size edit (intent-mismatch showed 0 changed files). Rebuild the index from content;
  regression test added
- Eval on 17 cases (deterministic): precision 1.00, recall 0.92, FPR 0, acceptable 0.94.
  migration-drop-column is a documented false negative (F4 excludes migrations); labels
  were not tuned to the engine
- Dark mode follows prefers-color-scheme (CSS only); checked at 1366/1024 px

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" && git log --oneline | head -1 && git remote -v | wc -l
```

<details><summary>Tool result</summary>

```
clean-refactor           LOW_RISK         score   0  findings 0  coverage high
leaked-secret            BLOCK            score  15  findings 3  coverage high
silent-breaker           HIGH_RISK        score  10  findings 2  coverage high
trojan-horse             HIGH_RISK        score  45  findings 7  coverage high
      86
af7c804 Add the five remaining plan fixtures; fix fixture diff loss; dark mode
       0
```

</details>


