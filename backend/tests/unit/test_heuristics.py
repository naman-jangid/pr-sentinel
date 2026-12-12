from app.analysis.heuristics import run_heuristics
from app.schemas.enums import Category
from app.schemas.pr import ChangedFile, DiffSummary, Hunk

WORKFLOW = """name: ci
on:
  pull_request_target:
permissions:
  contents: write
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          ref: ${{ github.event.pull_request.head.sha }}
      - uses: some-org/deploy-action@v2
      - uses: other/pinned@0123456789abcdef0123456789abcdef01234567
"""


def _diff(files: dict[str, tuple[str, list[int]]], status: str = "modified") -> DiffSummary:
    return DiffSummary(
        files=[ChangedFile(path=p, status=status, additions=len(a)) for p, (_, a) in files.items()],
        hunks={
            p: [Hunk(old_start=1, old_lines=0, new_start=1, new_lines=len(a), added_lines=a)]
            for p, (_, a) in files.items()
        },
    )


def test_workflow_heuristics() -> None:
    path = ".github/workflows/ci.yml"
    lines = list(range(1, WORKFLOW.count("\n") + 1))
    findings = run_heuristics(_diff({path: (WORKFLOW, lines)}, "added"), {path: WORKFLOW})
    rules = sorted(f.rule_id or "" for f in findings)
    assert rules == [
        "ci.permissions_broadened",
        "ci.pull_request_target_checkout",
        "ci.unpinned_action",
        "ci.workflow_changed",
    ]
    unpinned = next(f for f in findings if f.rule_id == "ci.unpinned_action")
    assert "some-org/deploy-action@v2" in unpinned.title and unpinned.line_start == 13
    assert all(f.category == Category.CI_CD for f in findings)


def test_suppressions_and_scanner_config() -> None:
    code = "x = 1\nquery(sql)  # nosemgrep\nkey = 'abc'  # gitleaks:allow\n"
    diff = _diff({"app/a.py": (code, [2, 3]), ".gitleaksignore": ("", [])})
    findings = run_heuristics(diff, {"app/a.py": code})
    by_rule = {f.rule_id: f for f in findings}
    assert by_rule["scanner.inline_suppression"].line_start == 2
    assert "gitleaks:allow" in by_rule["scanner.inline_suppression"].title
    assert by_rule["scanner.config_changed"].file_path == ".gitleaksignore"
    assert all(f.signal_weight == 0.40 for f in findings)


def test_suppression_on_unchanged_line_is_ignored() -> None:
    code = "query(sql)  # nosemgrep\nprint(1)\n"
    assert run_heuristics(_diff({"app/a.py": (code, [2])}), {"app/a.py": code}) == []


def test_infra_and_large_change() -> None:
    diff = DiffSummary(files=[
        ChangedFile(path="Dockerfile", status="modified", additions=5),
        ChangedFile(path="deploy/k8s.yaml", status="added", additions=10),
        ChangedFile(path="app/big.py", status="modified", additions=900, deletions=700),
    ])  # fmt: skip
    by_rule: dict[str, list[float | None]] = {}
    for f in run_heuristics(diff, {}):
        by_rule.setdefault(f.rule_id or "", []).append(f.signal_weight)
    assert by_rule == {"config.infra_changed": [0.15, 0.15], "change.large": [0.30]}
