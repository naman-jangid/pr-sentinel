# Tricky bug: GuardDog crash hidden behind a rate limit

Excerpt from the main Claude Code session (2026-12-13, model claude-opus-5-5), copied verbatim from the raw log by `scripts/export_ai_sessions.py`. Tool output is shortened and secrets are redacted; see the README in this folder.

---

## Prompt 13 — 2026-12-13 16:24 UTC

ok let me know once tests pass

**Assistant:**

Host tests already pass. I'll also run the scanner integration tests in the container to cover everything:

**Tool call — `Bash`**

```
PRS_NETWORK_TESTS=1 make test-scanners 2>&1 | grep -E "passed|failed|error" | tail -3
```

<details><summary>Tool result</summary>

```
E         {'guarddog': 'error'} != {'guarddog': 'ok'}
        if result.error == "not_found":
=========== 2 failed, 2 passed, 1 skipped, 197 deselected in 33.42s ============
```

</details>

**Tool call — `Bash`**

```
grep -n "test-scanners" -A3 Makefile; PRS_NETWORK_TESTS=1 make test-scanners 2>&1 | grep -E "FAILED|SKIPPED|Error|error|stderr|429|ecosyste|Traceback" | head -20
```

<details><summary>Tool result</summary>

```
8:.PHONY: help env up down logs ps db dev-backend dev-frontend migrate test test-backend test-frontend test-scanners demo-secret demo-all eval lint fmt clean
9-
10-help: ## Show available commands
11-	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-15s\033[0m %s\n", $$1, $$2}'
--
49:test-scanners: ## Scanner integration tests inside the backend container
50-	$(COMPOSE) run --rm --no-deps --entrypoint "" backend pytest -m scanners -p no:cacheprovider
51-
52-eval: ## Evaluation harness: every labelled fixture, 3 modes, real pipeline -> eval-results/ + docs/evaluation.md
E       AssertionError: assert {'semgrep': '...dog': 'error'} == {'semgrep': '...arddog': 'ok'}
E         {'guarddog': 'error'} != {'guarddog': 'ok'}
tests/integration/test_scanners_installed.py:10: AssertionError
        change = DependencyChange(ecosystem="npm", name="quickfmt-currency", new_version="1.0.3",
change = DependencyChange(ecosystem='npm', name='quickfmt-currency', old_version=None, new_version='1.0.3', change_type='added'...path=None, lockfile_path=None, is_direct=True, is_dev=False, importers=[], metadata=None, signals=[], package_risk=0.0)
        """
[... 849 chars cut]
```

</details>

**Assistant:**

GuardDog is failing inside the test container. Investigating:

**Tool call — `Bash`**

```
docker compose run --rm --no-deps --entrypoint "" backend sh -c 'guarddog --version; echo "exit=$?"' 2>&1 | grep -v Container | tail -15; docker compose exec backend sh -c 'guarddog --version; echo "exit=$?"' 2>&1 | tail -3
```

<details><summary>Tool result</summary>

```
    return self._get_top_packages_with_refresh(
           ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^
        packages_filename="top_rubygems_packages.json",
        ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
        popular_packages_url=url,
        ^^^^^^^^^^^^^^^^^^^^^^^^^
        refresh_days=30,
        ^^^^^^^^^^^^^^^^
    )
    ^
  File "/opt/uv-tools/guarddog/lib/python3.13/site-packages/guarddog/analyzer/metadata/typosquatting.py", line 109, in _get_top_packages_with_refresh
    with open(top_packages_path, "w+") as f:
         ~~~~^^^^^^^^^^^^^^^^^^^^^^^^^
PermissionError: [Errno 13] Permission denied: '/opt/uv-tools/guarddog/lib/python3.13/site-packages/guarddog/analyzer/metadata/resources/top_rubygems_packages.json'
exit=1
         ~~~~^^^^^^^^^^^^^^^^^^^^^^^^^
PermissionError: [Errno 13] Permission denied: '/opt/uv-tools/guarddog/lib/python3.13/site-packages/guarddog/analyzer/metadata/resources/top_rubygems_packages.json'
exit=1
```

</details>

**Tool call — `Bash`**

```
docker compose exec backend sh -c 'sed -n 60,125p /opt/uv-tools/guarddog/lib/python3.13/site-packages/guarddog/analyzer/metadata/typosquatting.py; ls -la --time-style=full-iso /opt/uv-tools/guarddog/lib/python3.13/site-packages/guarddog/analyzer/metadata/resources/; date -u'
```

<details><summary>Tool result</summary>

```
        Returns:
            set: Set of package names
        """
        resources_dir = TOP_PACKAGES_CACHE_LOCATION
        if resources_dir is None:
            resources_dir = os.path.abspath(
                os.path.join(os.path.dirname(__file__), "resources")
            )

        top_packages_path = os.path.join(resources_dir, packages_filename)
        log.debug(f"Loading cache from: {top_packages_path}")

        cache_data = self._load_cache_file(top_packages_path)

        if cache_data:
            log.debug(f"Cache loaded successfully with keys: {list(cache_data.keys())}")
        else:
            log.debug("Cache is empty or invalid")

        top_packages_information = cache_data.get("packages") if cache_data else None

        # Enable refresh if URL is provided
        enable_refresh = popular_packages_url is not None
        is_expired = self._cache_is_expired(cache_data, days=refresh_days)
        log.debug(
            f"Cache expired check: {is_expired} (refresh enabled: {enable_refresh})"
        )

        if enable_refresh and is_expired and popular_packages_url is not None:
            log.info(
                f"Cache is expired, attempting to refresh f
[... 2034 chars cut]
```

</details>

**Tool call — `Bash`**

```
docker compose exec backend sh -c 'cd /opt/uv-tools/guarddog/lib/python3.13/site-packages/guarddog; grep -rn "TOP_PACKAGES_CACHE_LOCATION\|os.environ\|getenv" --include=*.py . | head; grep -n "ecosyste\|refresh_days\|popular_packages_url=" -r analyzer/metadata/*.py analyzer/metadata/*/*.py | head'; grep -n "guarddog\|GUARDDOG" backend/Dockerfile backend/app/scanners/guarddog.py docker-compose.yml | head -20
```

<details><summary>Tool result</summary>

```
./analyzer/metadata/npm/risky_new_dependency.py:205:        sandbox_choice = os.environ.get("GUARDDOG_SUBSCAN_SANDBOX")
./analyzer/metadata/typosquatting.py:13:from guarddog.utils.config import TOP_PACKAGES_CACHE_LOCATION
./analyzer/metadata/typosquatting.py:63:        resources_dir = TOP_PACKAGES_CACHE_LOCATION
./scanners/scanner.py:374:        user = os.getenv("GIT_USERNAME")
./scanners/scanner.py:375:        personal_access_token = os.getenv("GH_TOKEN")
./utils/config.py:9:    os.environ.get("GUARDDOG_PARALLELISM", multiprocessing.cpu_count())
./utils/config.py:18:    os.environ.get("GUARDDOG_VERIFY_EXHAUSTIVE_DEPENDENCIES", "false").lower() == "true"
./utils/config.py:27:    os.environ.get("GUARDDOG_NPM_INCLUDE_DEV_DEPENDENCIES", "false").lower() == "true"
./utils/config.py:39:    os.environ.get("GUARDDOG_NEW_DEPENDENCY_RISK_THRESHOLD", 5.0)
./utils/config.py:46:TOP_PACKAGES_CACHE_LOCATION: str = os.environ.get(
analyzer/metadata/__init__.py:7:from guarddog.ecosystems import ECOSYSTEM
analyzer/metadata/__init__.py:10:def get_metadata_detectors(ecosystem: ECOSYSTEM) -> dict[str, Detector]:
analyzer/metadata/__init__.py:11:    match (ecosystem):
analyzer/metadata/potentially_comp
[... 1328 chars cut]
```

</details>

**Assistant:**

GuardDog reads the `GUARDDOG_TOP_PACKAGES_CACHE_LOCATION` setting. Let me see how our adapter passes environment variables to it:

**Tool call — `Bash`**

```
docker compose exec backend sed -n 44,50p /opt/uv-tools/guarddog/lib/python3.13/site-packages/guarddog/utils/config.py; sed -n 60,95p backend/app/scanners/guarddog.py; grep -n "guarddog\|env" backend/app/scanners/versions.py | head; grep -n "def run\|env_extra\|extra_env\|SAFE_ENV\|def _env\|HOME" backend/app/scanners/runner.py | head; sed -n 40,75p backend/Dockerfile
```

<details><summary>Tool result</summary>

```
- Default: guarddog/analyzer/metadata/resources
"""
TOP_PACKAGES_CACHE_LOCATION: str = os.environ.get(
    "GUARDDOG_TOP_PACKAGES_CACHE_LOCATION",
    os.path.abspath(
        os.path.join(os.path.dirname(__file__), "../analyzer/metadata/resources")
    ),
async def scan_package(
    change: DependencyChange, out_dir: Path, local_dir: Path | None
) -> dict[str, Any]:
    """Returns GuardDog's `results` mapping (rule id -> matches). Raises GuardDogError."""
    if local_dir is not None:
        target = str(
            copy_local_package(local_dir, out_dir / "guarddog" / change.name.replace("/", "__"))
        )
        version = None
    else:
        target = change.name
        version = (change.new_version or "").lstrip("^~=<>! ") or None
    work = out_dir / "guarddog-home"
    work.mkdir(parents=True, exist_ok=True)
    result = await run_command(
        build_command(change.ecosystem, target, version),
        timeout_s=TIMEOUT_S,
        cwd=work,
        home=work,
        max_stdout=_MAX_REPORT_BYTES,
    )
    if result.error == "not_found":
        raise GuardDogError("GuardDog is not installed in this environment")
    if result.timed_out:
        raise GuardDogError(
[... 3393 chars cut]
```

</details>

**Tool call — `Bash`**

```
cd /Users/<user>/Desktop/pr-sentinel/backend && sed -n 1,35p app/scanners/versions.py; grep -n "^USER\|useradd\|^ENV\|mkdir\|chown" Dockerfile; grep -n "^import\|^from" app/scanners/guarddog.py
```

<details><summary>Tool result</summary>

```
"""Scanner availability probe (`<tool> --version`), cached for the process lifetime."""

from __future__ import annotations

import asyncio
import re

from app.scanners.runner import run_command
from app.schemas.health import ScannerCheck, ScannerKey

VERSION_COMMANDS: dict[ScannerKey, tuple[str, ...]] = {
    "semgrep": ("semgrep", "--version"),
    "gitleaks": ("gitleaks", "version"),
    "osv_scanner": ("osv-scanner", "--version"),
    "guarddog": ("guarddog", "--version"),
}

# Tool-specific environment: no telemetry, no update checks.
TOOL_ENV = {
    "SEMGREP_SEND_METRICS": "off",
    "SEMGREP_ENABLE_VERSION_CHECK": "0",
}

_VERSION_RE = re.compile(r"(\d+\.\d+\.\d+)")
_PROBE_TIMEOUT_S = 60.0

_cache: dict[ScannerKey, ScannerCheck] | None = None
_lock = asyncio.Lock()


async def probe_scanner(name: ScannerKey) -> ScannerCheck:
    result = await run_command(
        VERSION_COMMANDS[name], timeout_s=_PROBE_TIMEOUT_S, env_extra=TOOL_ENV, max_stdout=64 * 1024
    )
    if result.error == "not_found":
23:ENV PYTHONDONTWRITEBYTECODE=1 \
78:      mkdir -p "$dst/$d"; cp -r "$src/$d/." "$dst/$d/"; \
86:ENV SEMGREP_RULES_DIR=/opt/semgrep-rules
89:RUN useradd --create-home --uid 10001
[... 296 chars cut]
```

</details>

**Tool call — `Bash`**

```
sed -n 86,101p Dockerfile
```

<details><summary>Tool result</summary>

```
ENV SEMGREP_RULES_DIR=/opt/semgrep-rules

# --- Application -----------------------------------------------------------------------------
RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin app
WORKDIR /app

COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-install-project

COPY . .
RUN uv sync --frozen && chmod 0755 docker-entrypoint.sh

ENV PATH="/opt/venv/bin:${PATH}" \
    WORKSPACE_ROOT=/tmp/pr-sentinel/workspaces

USER app
```

</details>

**Tool call — `Bash`**

```
python3 - <<'EOF'
from pathlib import Path
p = Path("Dockerfile"); s = p.read_text()
old = '''RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin app
'''
new = '''RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin app

# GuardDog refreshes its popular-package lists (typosquatting) when they are >30 days old and
# writes them next to its code, which the non-root user cannot write: a successful refresh then
# crashed every run. Give it a cache the app user owns, seeded from the lists bundled with it.
ENV GUARDDOG_TOP_PACKAGES_CACHE_LOCATION=/var/cache/guarddog
RUN mkdir -p /var/cache/guarddog \\
    && cp /opt/uv-tools/guarddog/lib/python3.*/site-packages/guarddog/analyzer/metadata/resources/* /var/cache/guarddog/ \\
    && chown -R app:app /var/cache/guarddog
'''
assert old in s; p.write_text(s.replace(old, new, 1))

p = Path("app/scanners/versions.py"); s = p.read_text()
s = s.replace('import asyncio\nimport re\n', 'import asyncio\nimport os\nimport re\n')
s = s.replace('''# Tool-specific environment: no telemetry, no update checks.
TOOL_ENV = {
    "SEMGREP_SEND_METRICS": "off",
    "SEMGREP_ENABLE_VERSION_CHECK": "0",
}
''', '''# Tool-specific environment: no telemetry, no update checks. GuardDog's writable list cache is
# the only variable passed through from the backend's own environment (set in the Dockerfile).
TOOL_ENV = {
    "SEMGREP_SEND_METRICS": "off",
    "SEMGREP_ENABLE_VERSION_CHECK": "0",
    **{
        key: value
        for key in ("
[... 668 chars cut]
```

<details><summary>Tool result</summary>

```
app/scanners/guarddog.py:11:from app.scanners.versions import TOOL_ENV
app/scanners/guarddog.py:80:        env_extra=TOOL_ENV,
app/scanners/versions.py:21:TOOL_ENV = {
app/scanners/versions.py:40:        VERSION_COMMANDS[name], timeout_s=_PROBE_TIMEOUT_S, env_extra=TOOL_ENV, max_stdout=64 * 1024
```

</details>

**Assistant:**

Rebuilding the image and re-running the scanner tests, with the live OSV test switched on this time:

**Tool call — `Bash`**

```
cd /Users/<user>/Desktop/pr-sentinel && make up 2>&1 | grep -iE "error|Frontend:" | tail -3; docker compose run --rm --no-deps --entrypoint "" -e PRS_NETWORK_TESTS=1 backend pytest -m scanners -p no:cacheprovider -q 2>&1 | grep -E "passed|failed|FAILED|SKIPPED" | tail -5; docker compose exec backend sh -c 'ls -la /var/cache/guarddog | head -8'
```

<details><summary>Tool result</summary>

```
Frontend: http://localhost:3000   API: http://localhost:8000/api/docs
5 passed, 197 deselected in 36.41s
total 748
drwxr-xr-x 2 app  app    4096 Dec 13 16:27 .
drwxr-xr-x 1 root root   4096 Dec 13 16:27 ..
-rw-r--r-- 1 app  app      11 Dec 13 16:27 placeholder_email_domains.txt
-rw-r--r-- 1 app  app  121633 Dec 13 16:27 top_go_packages.json
-rw-r--r-- 1 app  app  225024 Dec 13 16:27 top_npm_packages.json
-rw-r--r-- 1 app  app  378971 Dec 13 16:27 top_pypi_packages.json
-rw-r--r-- 1 app  app   24112 Dec 13 16:27 top_rubygems_packages.json
```

</details>

**Assistant:**

All 5 scanner tests pass, including live OSV. Final full check: host lint and tests, backend health, and the four demos:

**Tool call — `Bash`**

```
make lint > /private/tmp/claude-503/s/107884990331/scratchpad/lint.log 2>&1; echo "lint exit $?"; make test 2>&1 | grep -E "passed|failed" | tail -3; curl -s localhost:8000/api/v1/health/ready | python3 -c 'import sys,json; d=json.load(sys.stdin); print("ready:", d["status"], {k:v.get("status") for k,v in d.get("scanners",{}).items()} or d.get("checks"))'; make demo-all 2>&1 | grep -E "^\S.*(BLOCK|RISK|REVIEW)"
```

<details><summary>Tool result</summary>

```
lint exit 0
====================== 197 passed, 5 deselected in 9.52s =======================
 Test Files  10 passed (10)
      Tests  52 passed (52)
ready: ok {'database': {'status': 'ok', 'detail': None}, 'migrations': {'status': 'ok', 'current': 'd4e5f6a7b8c9', 'head': 'd4e5f6a7b8c9'}, 'scanners': {'semgrep': {'status': 'ok', 'version': '1.189.0'}, 'gitleaks': {'status': 'ok', 'version': '8.30.1'}, 'osv_scanner': {'status': 'ok', 'version': '2.7.1'}, 'guarddog': {'status': 'ok', 'version': '3.2.0'}}}
clean-refactor           LOW_RISK         score   0  findings 0  coverage high
leaked-secret            BLOCK            score  15  findings 3  coverage high
silent-breaker           HIGH_RISK        score  10  findings 2  coverage high
trojan-horse             HIGH_RISK        score  45  findings 7  coverage high
```

</details>

**Tool call — `Bash`**

```
python3 - <<'EOF'
from pathlib import Path
p = Path("PROJECT_CONTEXT.md"); s = p.read_text()
a = s.index("- **GuardDog makes outbound calls.**"); b = s.index("\n", a)
s = s[:a] + ("- **GuardDog makes outbound calls.** It contacts `packages.ecosyste.ms` to refresh its popular-package lists (typosquatting) when they are more than 30 days old. Scanner subprocess traffic does not pass through `SafeHttpClient`; this is part of the D3 residual risk and is in scope for the post-MVP egress allowlist.\n"
"- **GuardDog crash (fixed 2026-12-13).** A successful list refresh used to crash GuardDog, because it wrote into its own read-only install folder (exit 1, which surfaced as `guarddog: error`). It went unnoticed while the refresh kept failing with 429. GuardDog now uses `GUARDDOG_TOP_PACKAGES_CACHE_LOCATION=/var/cache/guarddog`, which the app user owns and which is seeded at build time; this is the only variable passed through the scrubbed scanner env.") + s[b:]
p.write_text(s)
EOF
git add -A && git commit -q -m "Fix GuardDog crash when its popular-package lists refresh

GuardDog writes refreshed typosquatting lists next to its own code, which the non-root
user cannot write; once the upstream fetch stopped being rate-limited every run exited 1.
Point it at an app-owned cache seeded at build time and pass that one variable through
the scrubbed scanner environment.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" && git log --oneline | head -1; git remote -v | wc -l
```

<details><summary>Tool result</summary>

```
5890866 Fix GuardDog crash when its popular-package lists refresh
       0
```

</details>

**Assistant:**

All tests pass now, but only after a fix: one scanner had started failing.

| Check | Result |
|---|---|
| Lint and type checks (on your Mac) | ✅ |
| Backend tests (on your Mac, Python 3.15.3) | ✅ 197 passed |
| Frontend tests | ✅ 52 passed |
| Real scanner tests in Docker, including live OSV | ✅ 5 passed |
| Backend health | ✅ database, migrations and all 4 scanners ok |
| Demos | ✅ clean-refactor LOW_RISK, leaked-secret BLOCK, silent-breaker HIGH_RISK, trojan-horse HIGH_RISK |

**What broke:** GuardDog, the scanner that checks new packages, began crashing on every run today. It periodically downloads lists of popular package names and saves them in its own install folder. The app's non-root user can't write to that folder. Until today the download kept being rate-limited, so GuardDog never tried to save and the crash stayed hidden.

**Fix:** GuardDog now saves those lists to its own cache folder that the app user can write to, filled from GuardDog's bundled lists when the image is built. The failing tests went from 2 failures to all passing.

Committed locally, nothing pushed.

**Next:** add `GEMINI_API_KEY` and `GEMINI_MODEL` to `.env`, run `make up`, then paste the prompt at the top of `TODO.md`.

