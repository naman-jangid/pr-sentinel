#!/usr/bin/env python3
"""Run demo scenarios through the running API and print verdicts (stdlib only).

Usage: python3 scripts/demo.py [scenario-key ...]   (no keys = every demo scenario)
API base: $PRS_API (default http://localhost:8000/api/v1)
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request

API = os.environ.get("PRS_API", "http://localhost:8000/api/v1").rstrip("/")
if not API.startswith(("http://localhost", "http://127.0.0.1")):
    sys.exit("PRS_API must point at a local PR Sentinel instance")


def call(method: str, path: str) -> dict:
    req = urllib.request.Request(API + path, method=method, data=b"{}" if method == "POST" else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - local URL checked above
        return json.loads(resp.read())


def run(key: str) -> bool:
    created = call("POST", f"/demo/scenarios/{key}/analyses")
    analysis_id = created["analysis_id"]
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        view = call("GET", f"/analyses/{analysis_id}")
        if view["status"] in ("completed", "failed"):
            break
        time.sleep(1)
    else:
        print(f"{key:<24} TIMEOUT  {analysis_id}")
        return False
    if view["status"] == "failed":
        print(f"{key:<24} FAILED   {view['error']['code']}: {view['error']['message']}")
        return False
    report = call("GET", f"/analyses/{analysis_id}/report")
    findings = report["findings"]
    print(f"{key:<24} {report['verdict']['final']:<16} score {report['analysis']['risk_score']:>3}  "
          f"findings {len(findings)}  coverage {report['assessment']['coverage']['level']}")
    for f in findings:
        where = f"{f.get('file_path') or f.get('package_name')}:{f.get('line_start') or ''}"
        print(f"    {f['display_id']:<4} {f['severity']:<9} {f['title']}  [{where}]")
        for ev in f["evidence"][:1]:
            if ev.get("snippet"):
                print(f"         evidence: {ev['snippet']}")
    print(f"    report: http://localhost:3000/analyses/{analysis_id}")
    return True


def main() -> int:
    keys = sys.argv[1:] or [s["key"] for s in json.loads(
        urllib.request.urlopen(API + "/demo/scenarios", timeout=10).read())]  # noqa: S310
    try:
        ok = all([run(k) for k in keys])
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:300]
        print(f"API returned HTTP {exc.code}: {detail}")
        return 1
    except urllib.error.URLError as exc:
        print(f"API not reachable at {API} ({exc}); run `make up` first")
        return 1
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
