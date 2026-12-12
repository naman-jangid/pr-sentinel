from pathlib import Path

import pytest

from app.scanners import gitleaks
from app.schemas.enums import Category, Confidence, Introduced, Provenance, Severity
from app.schemas.pr import Workspace

LEAK = {
    "RuleID": "aws-access-token",
    "Description": "Identified a pattern that may indicate AWS credentials",
    "File": "app/settings.py",
    "StartLine": 6,
    "EndLine": 6,
    "Match": 'AWS_ACCESS_KEY_ID = "REDACTED"',
    "Secret": "REDACTED",
    "Commit": "0123456789abcdef0123",
    "Entropy": 3.9,
    "Fingerprint": "0123456789abcdef0123:app/settings.py:aws-access-token:6",
}


def test_parse_report_maps_leak_to_redacted_scanner_finding() -> None:
    [finding] = gitleaks.parse_report([LEAK, dict(LEAK)])  # duplicate is collapsed
    assert finding.category == Category.SECRET
    assert finding.provenance == Provenance.SCANNER
    assert finding.introduced == Introduced.INTRODUCED
    assert (finding.severity, finding.confidence) == (Severity.CRITICAL, Confidence.HIGH)
    assert (finding.file_path, finding.line_start) == ("app/settings.py", 6)
    assert finding.evidence[0].snippet == 'AWS_ACCESS_KEY_ID = "REDACTED"'


def test_parse_report_rejects_unsafe_paths_and_bad_entries() -> None:
    bad = [{**LEAK, "File": "../etc/passwd"}, {**LEAK, "File": "/abs"}, {"nope": 1}]
    assert gitleaks.parse_report(bad) == []
    assert gitleaks.parse_report(None) == []
    with pytest.raises(ValueError):
        gitleaks.parse_report({"not": "a list"})


def test_unredacted_match_is_redacted_again() -> None:
    raw_key = "AKIA" + "Q" * 16  # shaped like an AWS key id, obviously fake
    [finding] = gitleaks.parse_report([{**LEAK, "Match": f'KEY = "{raw_key}"'}])
    assert raw_key not in (finding.evidence[0].snippet or "")


@pytest.mark.parametrize(
    ("rule", "path", "expected"),
    [
        ("aws-access-token", "src/a.py", (Severity.CRITICAL, Confidence.HIGH)),
        ("aws-access-token", "tests/test_a.py", (Severity.HIGH, Confidence.LOW)),
        ("generic-api-key", "src/a.py", (Severity.MEDIUM, Confidence.LOW)),
        ("some-other-rule", "src/a.py", (Severity.HIGH, Confidence.MEDIUM)),
        ("private-key", "examples/key.pem", (Severity.HIGH, Confidence.LOW)),
    ],
)
def test_classify(rule: str, path: str, expected: tuple[Severity, Confidence]) -> None:
    assert gitleaks.classify(rule, path) == expected


def test_command_scans_only_pr_commits_with_server_config(tmp_path: Path) -> None:
    ws = Workspace(
        root=tmp_path, repo_dir=tmp_path / "repo", base_dir=tmp_path / "base", out_dir=tmp_path / "out",
        base_sha="b" * 40, head_sha="h" * 40, merge_base_sha="m" * 40,
    )  # fmt: skip
    argv = gitleaks.build_command(ws, tmp_path / "r.json", tmp_path / "ignore")
    assert argv[:3] == ["gitleaks", "git", str(ws.repo_dir)]
    assert argv[argv.index("--log-opts") + 1] == f"{'m' * 40}..{'h' * 40}"
    assert argv[argv.index("--config") + 1] == str(gitleaks.CONFIG_PATH)
    assert "--redact=100" in argv
    assert gitleaks.CONFIG_PATH.is_file()
