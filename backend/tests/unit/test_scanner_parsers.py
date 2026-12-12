"""Semgrep and OSV parsers against outputs captured from the real pinned tools."""

import json
from pathlib import Path

import pytest

from app.scanners import osv, semgrep
from app.schemas.enums import Category, Confidence, Introduced, Severity
from app.schemas.pr import ChangedFile, DiffSummary, Hunk

DATA = Path(__file__).resolve().parents[1] / "data"


def test_semgrep_report_security_only_with_introduced_lines(tmp_path: Path) -> None:
    (tmp_path / "app").mkdir()
    (tmp_path / "app/db.py").write_text("\n".join(f"line {i}" for i in range(1, 15)))
    diff = DiffSummary(
        files=[ChangedFile(path="app/db.py", status="modified", language="python")],
        hunks={
            "app/db.py": [Hunk(old_start=1, old_lines=1, new_start=7, new_lines=1, added_lines=[7])]
        },
    )
    data = json.loads((DATA / "semgrep_db_py.json").read_text())
    findings, errors = semgrep.parse_report(data, diff, tmp_path)
    assert errors == 0
    rules = sorted(f.rule_id or "" for f in findings)
    assert "python.lang.correctness.unchecked-subprocess-call" not in rules  # not security
    assert "sentinel.python.sql-built-from-string" in rules
    assert all(not r.startswith("opt.") for r in rules)
    by_line = {}
    for f in findings:
        by_line.setdefault(f.line_start, set()).add(f.introduced)
    assert by_line[7] == {Introduced.INTRODUCED} and by_line[12] == {Introduced.PRE_EXISTING}
    custom = next(f for f in findings if f.rule_id == "sentinel.python.sql-built-from-string")
    assert (custom.severity, custom.confidence, custom.category) == (
        Severity.HIGH,
        Confidence.MEDIUM,
        Category.SAST,
    )
    assert custom.evidence[0].snippet == "line 7"
    assert "CWE-89" in custom.title


def test_semgrep_rejects_bad_report() -> None:
    with pytest.raises(ValueError):
        semgrep.parse_report([], DiffSummary(files=[]), Path("."))


def test_semgrep_target_selection_and_command() -> None:
    diff = DiffSummary(
        files=[
            ChangedFile(path="a.py", status="modified", language="python"),
            ChangedFile(path="gone.py", status="removed", language="python"),
            ChangedFile(
                path="dist/x.min.js", status="modified", language="javascript", is_generated=True
            ),
            ChangedFile(path=".github/workflows/ci.yml", status="added", language="yaml"),
            ChangedFile(path="README.md", status="modified", language="markdown"),
        ]
    )
    assert semgrep.select_targets(diff) == [".github/workflows/ci.yml", "a.py"]
    argv = semgrep.build_command(Path("/rules"), Path("/out.json"), ["a.py"])
    assert semgrep.rule_configs(Path("/nonexistent"), ["a.py"]) == []
    assert "--disable-nosem" in argv and "--x-ignore-semgrepignore-files" in argv
    assert argv[-2:] == ["--", "a.py"]


def test_clean_rule_id() -> None:
    assert (
        semgrep.clean_rule_id("opt.semgrep-rules.python.lang.security.x")
        == "python.lang.security.x"
    )
    assert semgrep.clean_rule_id("app.app.rules.semgrep.sentinel.python.y") == "sentinel.python.y"


def test_osv_report_parsing_and_severity() -> None:
    data = json.loads((DATA / "osv_lodash_4.17.20.json").read_text())
    vulns = osv.parse_report(data, Path("/tmp"))
    assert {v.primary for v in vulns} == {
        "GHSA-29mw-wpgm-hmr9",
        "GHSA-35jh-r3h4-6jhm",
        "GHSA-r5fr-rjxr-66jc",
        "GHSA-xxjr-mmjv-4gpg",
    }
    by_id = {v.primary: v for v in vulns}
    assert by_id["GHSA-35jh-r3h4-6jhm"].ids[1] == "CVE-2021-23337"
    assert osv.severity_of(by_id["GHSA-35jh-r3h4-6jhm"]) == (Severity.HIGH, Confidence.HIGH)  # 7.2
    assert osv.severity_of(by_id["GHSA-29mw-wpgm-hmr9"]) == (
        Severity.MEDIUM,
        Confidence.HIGH,
    )  # 5.3
    assert all(v.fixed for v in vulns)


def test_osv_base_head_diff() -> None:
    data = json.loads((DATA / "osv_lodash_4.17.20.json").read_text())
    vulns = osv.parse_report(data, Path("/tmp"))
    for v in vulns:
        v.lockfile = "package-lock.json"
    introduced = osv.to_findings(vulns, [], set())
    assert {f.introduced for f in introduced} == {Introduced.INTRODUCED}
    assert all(f.category == Category.DEPENDENCY_VULNERABILITY for f in introduced)
    existing = osv.to_findings(vulns, vulns, {"package-lock.json"})
    assert {f.introduced for f in existing} == {Introduced.PRE_EXISTING}
    f = introduced[0]
    assert f.package_name == "lodash" and f.package_ecosystem == "npm" and f.remediation


def test_osv_malicious_and_lockfile_args() -> None:
    mal = osv.Vuln(
        ecosystem="npm",
        name="evil",
        version="1.0.0",
        ids=["MAL-2026-1"],
        summary="",
        score=None,
        db_severity=None,
    )
    [finding] = osv.to_findings([mal], [], set())
    assert (
        finding.category == Category.SUPPLY_CHAIN_SIGNAL and finding.severity == Severity.CRITICAL
    )
    assert (
        osv.lockfile_arg(Path("/r/requirements-dev.txt"))
        == "requirements.txt:/r/requirements-dev.txt"
    )
    assert osv.is_osv_lockfile("svc/poetry.lock") and not osv.is_osv_lockfile("package.json")
