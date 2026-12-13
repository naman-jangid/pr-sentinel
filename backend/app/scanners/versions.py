"""Scanner availability probe (`<tool> --version`), cached for the process lifetime."""

from __future__ import annotations

import asyncio
import os
import re

from app.scanners.runner import run_command
from app.schemas.health import ScannerCheck, ScannerKey

VERSION_COMMANDS: dict[ScannerKey, tuple[str, ...]] = {
    "semgrep": ("semgrep", "--version"),
    "gitleaks": ("gitleaks", "version"),
    "osv_scanner": ("osv-scanner", "--version"),
    "guarddog": ("guarddog", "--version"),
}

# Tool-specific environment: no telemetry, no update checks. GuardDog's writable list cache is
# the only variable passed through from the backend's own environment (set in the Dockerfile).
TOOL_ENV = {
    "SEMGREP_SEND_METRICS": "off",
    "SEMGREP_ENABLE_VERSION_CHECK": "0",
    **{
        key: value
        for key in ("GUARDDOG_TOP_PACKAGES_CACHE_LOCATION",)
        if (value := os.environ.get(key))
    },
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
        return ScannerCheck(status="missing")
    if not result.ran or result.timed_out or result.exit_code != 0:
        return ScannerCheck(status="error")
    text = (result.stdout + b"\n" + result.stderr).decode("utf-8", errors="replace")
    match = _VERSION_RE.search(text)
    return ScannerCheck(status="ok", version=match.group(1) if match else None)


async def get_scanner_versions(refresh: bool = False) -> dict[ScannerKey, ScannerCheck]:
    """Probe all scanners concurrently once; later calls return the cached result.

    A cached result is only reused if every scanner was found, so a missing tool is re-probed.
    """
    global _cache
    async with _lock:
        if _cache is not None and not refresh:
            return _cache
        names = list(VERSION_COMMANDS)
        checks = await asyncio.gather(*(probe_scanner(n) for n in names))
        result = dict(zip(names, checks, strict=True))
        _cache = result if all(c.status == "ok" for c in checks) else None
        return result
