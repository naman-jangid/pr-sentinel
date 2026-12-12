"""Sensitive path classification from server-side rules (pure; loading takes text)."""

from __future__ import annotations

import re
from collections.abc import Iterable
from functools import lru_cache

import yaml

from app.schemas.repo import SensitiveCategory, SensitiveFile


def load_categories(text: str) -> list[SensitiveCategory]:
    """Parse the `categories:` mapping of sensitive_paths.yaml."""
    data = yaml.safe_load(text) or {}
    raw = data.get("categories", {})
    if not isinstance(raw, dict):
        raise ValueError("sensitive_paths: 'categories' must be a mapping")
    return [SensitiveCategory(name=str(name), **spec) for name, spec in raw.items()]


@lru_cache(maxsize=512)
def _glob_regex(pattern: str) -> re.Pattern[str]:
    out: list[str] = []
    i = 0
    while i < len(pattern):
        ch = pattern[i]
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif ch == "*":
            out.append("[^/]*")
            i += 1
        elif ch == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(ch))
            i += 1
    return re.compile("^" + "".join(out) + "$", re.IGNORECASE)


def glob_match(pattern: str, path: str) -> bool:
    return _glob_regex(pattern).match(path) is not None


def categories_for_path(
    path: str, categories: Iterable[SensitiveCategory]
) -> list[SensitiveCategory]:
    return [c for c in categories if any(glob_match(p, path) for p in c.paths)]


def classify_path(path: str, categories: Iterable[SensitiveCategory]) -> SensitiveFile | None:
    hits = categories_for_path(path, categories)
    if not hits:
        return None
    return SensitiveFile(
        path=path, categories=[c.name for c in hits], weight=max(c.weight for c in hits)
    )


def sensitive_files(
    paths: Iterable[str], categories: list[SensitiveCategory]
) -> list[SensitiveFile]:
    result = [sf for p in paths if (sf := classify_path(p, categories)) is not None]
    return sorted(result, key=lambda s: s.path)
