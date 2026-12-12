from app.analysis.blast_radius import compute_blast_radius
from app.schemas.pr import ChangedFile
from app.schemas.repo import SourceFile

from ._repo_helpers import categories, load_scenario


def _radius(key: str):  # type: ignore[no-untyped-def]
    head, base, changed = load_scenario(key)
    return compute_blast_radius(head, base, changed, categories())


def test_silent_breaker_scenario() -> None:
    br = _radius("silent-breaker")

    total = [s for s in br.changed_symbols if s.name == "Order.total"]
    assert len(total) == 1
    assert total[0].change == "removed" and total[0].kind == "field"
    assert total[0].file_path == "app/shared/models.py"

    stale = {s.path: s for s in br.stale_dependents}
    assert set(stale) == {
        "app/billing/invoice.py",
        "app/reports/revenue.py",
        "app/notifications/email.py",
    }
    assert stale["app/billing/invoice.py"].lines == [9, 14]
    assert stale["app/reports/revenue.py"].lines == [7]
    assert stale["app/notifications/email.py"].lines == [10]
    assert all(s.symbols == ["Order.total"] for s in stale.values())
    assert all(s.imports_from == "app/shared/models.py" for s in stale.values())
    assert "app/orders/create.py" not in stale  # updated in the PR

    tests = {t.path: t for t in br.related_tests}
    invoice_test = tests["tests/billing/test_invoice.py"]
    assert invoice_test.updated is False
    assert not any(t.updated for t in br.related_tests)

    assert stale["app/billing/invoice.py"].sensitive_categories == ["payments"]
    assert sorted(br.untested_changes) == ["app/orders/create.py", "app/shared/models.py"]
    assert br.changed_nodes == ["app/orders/create.py", "app/shared/models.py"]
    assert any("import-level" in n for n in br.notes)


def test_clean_refactor_scenario() -> None:
    br = _radius("clean-refactor")
    assert br.stale_dependents == []
    assert br.untested_changes == []
    assert br.sensitive_files == []
    assert any(t.path == "tests/test_formatting.py" and t.updated for t in br.related_tests)
    assert all(s.change == "added" for s in br.changed_symbols)
    assert {d.path for d in br.dependents} == {"app/reports/summary.py"}


def _cf(path: str, status: str = "modified", previous: str | None = None) -> ChangedFile:
    return ChangedFile(path=path, status=status, previous_path=previous)  # type: ignore[arg-type]


def test_bfs_depth_and_via_path() -> None:
    head = [
        SourceFile(path="a.py", text="def f(): ...\n"),
        SourceFile(path="b.py", text="import a\n"),
        SourceFile(path="c.py", text="import b\n"),
        SourceFile(path="d.py", text="import c\n"),
    ]
    br = compute_blast_radius(head, [SourceFile(path="a.py", text="x = 1\n")], [_cf("a.py")], [], 2)
    deps = {d.path: d for d in br.dependents}
    assert set(deps) == {"b.py", "c.py"}  # d.py is depth 3 > max_depth
    assert deps["b.py"].depth == 1 and deps["b.py"].via_path == ["b.py", "a.py"]
    assert deps["c.py"].depth == 2 and deps["c.py"].via_path == ["c.py", "b.py", "a.py"]


def test_removed_file_importers_are_stale() -> None:
    base = [SourceFile(path="lib/util.py", text="def helper_fn(): ...\n")]
    head = [SourceFile(path="main.py", text="from lib.util import helper_fn\nhelper_fn()\n")]
    br = compute_blast_radius(
        [*head, SourceFile(path="lib/__init__.py", text="")],
        base,
        [_cf("lib/util.py", "removed")],
        [],
    )
    assert [d.path for d in br.dependents] == ["main.py"]
    assert br.stale_dependents[0].lines == [1, 2]
    assert br.stale_dependents[0].symbols == ["helper_fn"]


def test_generic_symbol_names_ignored() -> None:
    head = [
        SourceFile(path="m.py", text="class A:\n    pass\n"),
        SourceFile(path="u.py", text="from m import A\nx = A()\nx.name = x.id\n"),
    ]
    base = [SourceFile(path="m.py", text="class A:\n    name: str\n    id: int\n")]
    br = compute_blast_radius(head, base, [_cf("m.py")], [])
    assert {s.name for s in br.changed_symbols} == {"A.name", "A.id"}
    assert br.stale_dependents == []


def test_package_importers_and_sensitive_files() -> None:
    head = [
        SourceFile(path="app/a.py", text="import requests\n"),
        SourceFile(path="tests/test_a.py", text="import requests\nimport app.a\n"),
        SourceFile(path="web/x.ts", text="import _ from 'lodash';\n"),
    ]
    changed = [_cf("app/a.py"), _cf("migrations/001.sql", "added")]
    br = compute_blast_radius(head, [SourceFile(path="app/a.py", text="")], changed, categories())
    assert br.package_importers["pypi:requests"] == ["app/a.py", "tests/test_a.py"]
    assert br.package_importers["npm:lodash"] == ["web/x.ts"]
    assert [(s.path, s.categories) for s in br.sensitive_files] == [
        ("migrations/001.sql", ["migrations"])
    ]
