#!/usr/bin/env python3
"""Run demo scenarios through the running API and print verdicts (stdlib only).

Usage: python3 scripts/demo.py [--ai auto|always|never] [--wait SECONDS] [scenario-key ...]
       (no keys = every demo scenario; --ai never makes no Gemini call)
API base: $PRS_API (default http://localhost:8000/api/v1)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

API = os.environ.get("PRS_API", "http://localhost:8000/api/v1").rstrip("/")
# The backend fails an analysis after ANALYSIS_TIMEOUT_S (600 s); wait a little longer than that.
ANALYSIS_WAIT_S = 660
# Errors that mean "not ready yet" (URLError is an OSError; a tuple keeps Python < 3.14 happy).
NOT_READY_ERRORS = (OSError, ValueError)
if not API.startswith(("http://localhost", "http://127.0.0.1")):
    sys.exit("PRS_API must point at a local PR Sentinel instance")


def call(method: str, path: str, body: dict | None = None) -> dict:
    data = json.dumps(body or {}).encode() if method == "POST" else None
    req = urllib.request.Request(  # noqa: S310 - local URL checked above
        API + path, method=method, data=data, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - local URL checked above
        return json.loads(resp.read())


def wait_until_ready(timeout_s: float) -> bool:
    """Poll /health/ready, so `make up && make demo-all` works while the backend starts."""
    deadline = time.monotonic() + timeout_s
    announced = False
    while True:
        try:
            status = call("GET", "/health/ready").get("status")
            if status in ("ok", "degraded"):
                if status == "degraded":
                    print("Backend is up but degraded (a scanner may be missing); continuing.")
                return True
        except NOT_READY_ERRORS:
            pass  # not listening yet, or 503 while the database starts
        if time.monotonic() >= deadline:
            return False
        if not announced:
            print(f"Waiting for the backend at {API} ...")
            announced = True
        time.sleep(2)


def run(key: str, ai_mode: str) -> bool:
    created = call("POST", f"/demo/scenarios/{key}/analyses", {"options": {"ai_mode": ai_mode}})
    analysis_id = created["analysis_id"]
    deadline = time.monotonic() + ANALYSIS_WAIT_S
    while time.monotonic() < deadline:
        view = call("GET", f"/analyses/{analysis_id}")
        if view["status"] in ("completed", "failed"):
            break
        time.sleep(1)
    else:
        print(f"{key:<24} STILL RUNNING after {ANALYSIS_WAIT_S}s; check the report later:")
        print(f"    report: http://localhost:3000/analyses/{analysis_id}")
        return False
    if view["status"] == "failed":
        print(f"{key:<24} FAILED   {view['error']['code']}: {view['error']['message']}")
        return False
    report = call("GET", f"/analyses/{analysis_id}/report")
    findings = report["findings"]
    ai = report.get("ai") or {}
    ai_note = ai.get("status", "?") + (f" ({ai['skip_reason']})" if ai.get("skip_reason") else "")
    print(
        f"{key:<24} {report['verdict']['final']:<16} score {report['analysis']['risk_score']:>3}  "
        f"findings {len(findings)}  coverage {report['assessment']['coverage']['level']}  "
        f"ai {ai_note}"
    )
    for f in findings:
        where = f"{f.get('file_path') or f.get('package_name')}:{f.get('line_start') or ''}"
        print(f"    {f['display_id']:<4} {f['severity']:<9} {f['title']}  [{where}]")
        for ev in f["evidence"][:1]:
            if ev.get("snippet"):
                print(f"         evidence: {ev['snippet']}")
    print(f"    report: http://localhost:3000/analyses/{analysis_id}")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Run demo scenarios through the local API.")
    parser.add_argument("keys", nargs="*", help="scenario keys (default: every demo scenario)")
    parser.add_argument(
        "--ai",
        choices=("auto", "always", "never"),
        default="auto",
        help="AI reasoning mode (never = no Gemini call; default auto)",
    )
    parser.add_argument(
        "--wait",
        type=float,
        default=120,
        help="seconds to wait for the backend to become ready (default 120)",
    )
    args = parser.parse_args()

    if not wait_until_ready(args.wait):
        print(
            f"Backend not ready at {API} after {args.wait:.0f}s. Start it with `make up` "
            "(check `make logs` if it is already running)."
        )
        return 1
    try:
        keys = args.keys or [s["key"] for s in call("GET", "/demo/scenarios")]  # type: ignore[union-attr]
        ok = all([run(k, args.ai) for k in keys])
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:300]
        print(f"API returned HTTP {exc.code}: {detail}")
        return 1
    except urllib.error.URLError as exc:
        print(f"API not reachable at {API} ({exc.reason}); run `make up` first")
        return 1
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
