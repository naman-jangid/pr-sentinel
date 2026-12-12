"""Shared helpers for repository-intelligence tests (tests may read the disk; analysis may not)."""

from __future__ import annotations

from pathlib import Path

from app.analysis.sensitive_paths import load_categories
from app.ingestion.classify import is_test_path
from app.rules import RULES_DIR
from app.schemas.pr import ChangedFile
from app.schemas.repo import SensitiveCategory, SourceFile

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURES = REPO_ROOT / "fixtures" / "scenarios"
RULES = RULES_DIR / "sensitive_paths.yaml"  # works in the repo and in the image (/app)


def categories() -> list[SensitiveCategory]:
    return load_categories(RULES.read_text(encoding="utf-8"))


def read_tree(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): p.read_text(encoding="utf-8")
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def src(files: dict[str, str]) -> list[SourceFile]:
    return [SourceFile(path=p, text=t) for p, t in files.items()]


def diff_trees(base: dict[str, str], head: dict[str, str]) -> list[ChangedFile]:
    changed: list[ChangedFile] = []
    for path in sorted(set(base) | set(head)):
        if path in base and path in head:
            if base[path] == head[path]:
                continue
            status = "modified"
        else:
            status = "added" if path in head else "removed"
        changed.append(ChangedFile(path=path, status=status, is_test=is_test_path(path)))  # type: ignore[arg-type]
    return changed


def load_scenario(key: str) -> tuple[list[SourceFile], list[SourceFile], list[ChangedFile]]:
    base = read_tree(FIXTURES / key / "base")
    head = read_tree(FIXTURES / key / "head")
    changed = diff_trees(base, head)
    base_changed = {c.path: base[c.path] for c in changed if c.path in base}
    return src(head), src(base_changed), changed
