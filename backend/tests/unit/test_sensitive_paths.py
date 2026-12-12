from app.analysis.sensitive_paths import (
    classify_path,
    glob_match,
    load_categories,
    sensitive_files,
)

from ._repo_helpers import categories


def test_glob_semantics() -> None:
    assert glob_match("**/auth/**", "app/auth/login.py")
    assert glob_match("**/auth/**", "auth/x.py")
    assert not glob_match("**/auth/**", "app/author/x.py")
    assert glob_match("*.py", "a.py")
    assert not glob_match("*.py", "pkg/a.py")
    assert glob_match(".github/workflows/**", ".github/workflows/ci.yml")
    assert glob_match("**/*.SQL", "db/migrations/001.sql")  # case-insensitive


def test_rules_file_categories() -> None:
    cats = categories()
    names = {c.name for c in cats}
    assert {
        "authentication",
        "authorization",
        "payments",
        "migrations",
        "api_contracts",
        "ci_cd",
        "infrastructure",
        "environment_config",
    } <= names
    by_name = {c.name: c for c in cats}
    assert by_name["ci_cd"].dimension == "cicd_config"
    assert all(0.4 <= c.weight <= 0.6 for c in cats)


def test_classification() -> None:
    cats = categories()
    hit = classify_path("app/billing/invoice.py", cats)
    assert hit is not None and hit.categories == ["payments"] and hit.weight == 0.6
    ci = classify_path(".github/workflows/ci.yml", cats)
    assert ci is not None and ci.categories == ["ci_cd"]
    assert classify_path("app/utils/formatting.py", cats) is None
    assert classify_path("alembic/versions/abc_add.py", cats) is not None
    assert classify_path("Dockerfile", cats) is not None
    multi = classify_path("app/auth/payments.py", cats)
    assert multi is not None and set(multi.categories) == {"authentication", "payments"}


def test_sensitive_files_sorted_and_loader() -> None:
    cats = load_categories("categories:\n  x: {weight: 0.5, paths: ['**/x/**']}\n")
    files = sensitive_files(["b/x/1.py", "a/x/2.py", "other.py"], cats)
    assert [f.path for f in files] == ["a/x/2.py", "b/x/1.py"]
