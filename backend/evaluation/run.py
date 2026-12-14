"""Run every labelled fixture through the REAL pipeline and compute metrics in three modes.

    make eval        (runs inside the backend container: real scanners, real workflow)

Modes:
- scanner_only:  conventional severity gate over the raw introduced scanner findings of the
                 deterministic run (no correlation, context, gates or floors).
- deterministic: the full PR Sentinel engine, AI disabled.
- llm:           the full engine with AI forced on; skipped (not faked) without Gemini config.

Writes <out>/<timestamp>.json and <out>/latest.md. Nothing here is estimated or invented.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.core.http import SafeHttpClient
from app.ingestion.github import GitHubClient
from app.llm.gemini import GeminiProvider
from app.llm.provider import LLMProvider
from app.persistence.db import Database
from app.risk_engine.policy import get_active_policy
from app.scanners.registry import REGISTRY_MAX_BYTES
from app.schemas.enums import AIMode, AnalysisStatus, SourceType, Verdict
from app.services import analyses as service
from app.services.analysis_runner import AnalysisRunner
from evaluation.metrics import MODES, Label, Outcome, scanner_only_verdict, summarize

EVAL_IP_HASH = "evaluation-harness"


def load_labels(root: Path) -> dict[str, Label]:
    labels = {}
    for path in sorted(root.glob("*/expected.json")):
        key = path.parent.name
        labels[key] = Label.from_json(key, json.loads(path.read_text(encoding="utf-8")))
    return labels


async def _run_mode(
    runner: AnalysisRunner, db: Database, keys: list[str], ai_mode: AIMode
) -> dict[str, Any]:
    policy = get_active_policy()
    ids = {}
    async with db.sessionmaker() as session:
        for key in keys:
            analysis, _ = await service.create_analysis(
                session,
                source_type=SourceType.FIXTURE,
                ai_mode=ai_mode,
                ip_hash=EVAL_IP_HASH,
                policy=policy,
                scenario_key=key,
            )
            ids[key] = analysis.id
    for analysis_id in ids.values():
        runner.submit(analysis_id)
    await runner.wait_idle()
    reports: dict[str, Any] = {}
    async with db.sessionmaker() as session:
        for key, analysis_id in ids.items():
            analysis = await service.load_analysis(session, analysis_id)
            if analysis.status != AnalysisStatus.COMPLETED.value:
                reports[key] = {"error": f"{analysis.error_code}: {analysis.error_message}"}
                continue
            report = (await service.build_report(session, analysis)).model_dump(mode="json")
            started, completed = analysis.started_at, analysis.completed_at
            report["_latency_s"] = (
                (completed - started).total_seconds() if started and completed else None
            )
            reports[key] = report
    return reports


def _outcome(key: str, mode: str, report: dict[str, Any]) -> Outcome:
    if "error" in report:
        return Outcome(key=key, mode=mode, verdict=None, error=report["error"])
    findings = report["findings"]
    if mode == "scanner_only":
        verdict, rules = scanner_only_verdict(findings)
        return Outcome(key=key, mode=mode, verdict=verdict, finding_rules=rules,
                       latency_s=report["_latency_s"])  # fmt: skip
    active = [f for f in findings if f["review_status"] != "false_positive"]
    ai = report["ai"]
    result = ai.get("result") or {}
    usage = result.get("usage") or {}
    return Outcome(
        key=key,
        mode=mode,
        verdict=Verdict(report["verdict"]["final"]),
        triggers=[t["rule_id"] for t in report["assessment"]["triggers"]],
        finding_rules=sorted({f["rule_id"] for f in active if f.get("rule_id")}),
        latency_s=report["_latency_s"],
        tokens_in=usage.get("input"),
        tokens_out=usage.get("output"),
        ai={
            "status": ai["status"],
            "skip_reason": ai.get("skip_reason"),
            "error": ai.get("error"),
            "validated": sum(1 for i in result.get("insights", []) if i["status"] == "validated"),
            "rejected": result.get("rejected_claims"),
            "escalated_to": result.get("escalated_to"),
            "deterministic_verdict": report["verdict"]["deterministic"],
        },
    )


def _fmt(value: Any) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.2f}"
    return str(value)


def render_markdown(result: dict[str, Any]) -> str:
    lines = [
        f"_Run {result['run_id']} · engine {result['engine_version']} · policy "
        f"`{result['policy_hash'][:19]}…` · {result['cases']} labelled cases_",
        "",
        "| Metric | " + " | ".join(m["mode"] for m in result["summary"]) + " |",
        "|---|" + "---|" * len(result["summary"]),
    ]
    metrics: list[tuple[str, Callable[[dict[str, Any]], str]]] = [
        ("Completed / failed", lambda m: f"{m['completed']} / {m['failed']}"),
        ("Precision (needs attention)", lambda m: _fmt(m["precision"])),
        ("Recall (needs attention)", lambda m: _fmt(m["recall"])),
        ("False-positive rate", lambda m: _fmt(m["false_positive_rate"])),
        ("Verdict exact", lambda m: _fmt(m["verdict_exact"])),
        ("Verdict acceptable", lambda m: _fmt(m["verdict_acceptable"])),
        ("Verdict within one level", lambda m: _fmt(m["verdict_within_one"])),
        ("Expected trigger recall", lambda m: _fmt(m["trigger_recall"])),
        ("Expected finding-rule recall", lambda m: _fmt(m["finding_rule_recall"])),
        ("Must-not trigger violations", lambda m: _fmt(m["must_not_violations"])),
        ("Latency p50 / p95 (s)", lambda m: f"{_fmt(m['latency_p50_s'])} / "
                                            f"{_fmt(m['latency_p95_s'])}"),
        ("AI calls succeeded / failed", lambda m: f"{_fmt(m['ai_succeeded'])} / "
                                                  f"{_fmt(m['ai_failed'])}"),
        ("AI insights validated / rejected", lambda m: f"{_fmt(m['ai_validated'])} / "
                                                       f"{_fmt(m['ai_rejected'])}"),
        ("Tokens in / out (out includes thinking)", lambda m: f"{_fmt(m['tokens_in'])} / "
                                                              f"{_fmt(m['tokens_out'])}"),
    ]  # fmt: skip
    for name, fn in metrics:
        lines.append(f"| {name} | " + " | ".join(fn(m) for m in result["summary"]) + " |")
    skipped = result.get("skipped_modes") or {}
    for mode, reason in skipped.items():
        lines.append(f"\nMode `{mode}` was not run: {reason}. No numbers are reported for it.")
    lines += ["", "| Scenario | Expected | " + " | ".join(result["modes_run"]) + " |",
              "|---|---|" + "---|" * len(result["modes_run"])]  # fmt: skip
    for key, row in result["per_scenario"].items():
        cells = []
        for mode in result["modes_run"]:
            o = row["outcomes"].get(mode) or {}
            verdict = o.get("verdict") or f"FAILED ({o.get('error')})"
            mark = "✓" if o.get("verdict") == row["expected"] else (
                "≈" if o.get("verdict") in row["acceptable"] else "✗")  # fmt: skip
            cells.append(f"{verdict} {mark}")
        lines.append(f"| {key} | {row['expected']} | " + " | ".join(cells) + " |")
    lines.append("\n✓ exact · ≈ in the label's acceptable set · ✗ disagrees with the label")
    return "\n".join(lines) + "\n"


async def evaluate(out_dir: Path, modes: list[str]) -> dict[str, Any]:
    settings = get_settings()
    labels = load_labels(settings.fixtures_root)
    if not labels:
        raise SystemExit(f"no labelled scenarios under {settings.fixtures_root}")
    db = Database(settings.database_url)
    http = SafeHttpClient()
    registry_http = SafeHttpClient(timeout_s=20.0, max_bytes=REGISTRY_MAX_BYTES)
    llm_http = SafeHttpClient(
        timeout_s=settings.llm_timeout_s, connect_timeout_s=20.0, max_bytes=2 * 1024 * 1024
    )
    llm: LLMProvider | None = None
    if settings.gemini_api_key is not None and settings.gemini_model is not None:
        llm = GeminiProvider(llm_http, settings.gemini_api_key, settings.gemini_model,
                             settings.llm_max_output_tokens)  # fmt: skip
    runner = AnalysisRunner(settings, db, GitHubClient(http), get_active_policy(), registry_http,
                            llm)  # fmt: skip
    keys = list(labels)
    outcomes: list[Outcome] = []
    skipped: dict[str, str] = {}
    try:
        if {"scanner_only", "deterministic"} & set(modes):
            reports = await _run_mode(runner, db, keys, AIMode.NEVER)
            for mode in ("scanner_only", "deterministic"):
                if mode in modes:
                    outcomes += [_outcome(k, mode, r) for k, r in reports.items()]
        if "llm" in modes:
            if llm is None:
                skipped["llm"] = "GEMINI_API_KEY / GEMINI_MODEL not configured"
            else:
                reports = await _run_mode(runner, db, keys, AIMode.ALWAYS)
                outcomes += [_outcome(k, "llm", r) for k, r in reports.items()]
    finally:
        await runner.shutdown()
        for client in (http, registry_http, llm_http):
            await client.aclose()
        await db.engine.dispose()

    modes_run = [m for m in MODES if m in modes and m not in skipped]
    policy = get_active_policy()
    from app import __version__

    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    result: dict[str, Any] = {
        "run_id": run_id,
        "engine_version": __version__,
        "policy_hash": policy.content_hash(),
        "llm_model": llm.model if llm else None,
        "cases": len(labels),
        "modes_run": modes_run,
        "skipped_modes": skipped,
        "summary": [summarize(labels, outcomes, m) for m in modes_run],
        "per_scenario": {
            k: {
                "expected": labels[k].expected_verdict.value,
                "acceptable": [v.value for v in labels[k].acceptable_verdicts],
                "category": labels[k].category,
                "outcomes": {
                    o.mode: {
                        "verdict": o.verdict.value if o.verdict else None,
                        "triggers": o.triggers,
                        "finding_rules": o.finding_rules,
                        "latency_s": o.latency_s,
                        "ai": o.ai or None,
                        "error": o.error,
                    }
                    for o in outcomes
                    if o.key == k
                },
            }
            for k in keys
        },
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{run_id}.json").write_text(json.dumps(result, indent=2) + "\n")
    (out_dir / "latest.md").write_text(render_markdown(result))
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--out", type=Path, default=Path("eval-results"))
    parser.add_argument("--modes", default=",".join(MODES))
    args = parser.parse_args()
    modes = [m for m in args.modes.split(",") if m in MODES]
    result = asyncio.run(evaluate(args.out, modes))
    sys.stdout.write(render_markdown(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
