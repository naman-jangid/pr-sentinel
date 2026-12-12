"""Load source files from a materialised workspace for the (pure) analysis modules."""

from __future__ import annotations

import os
import stat
from pathlib import Path

from app.ingestion.workspace import UnsafePathError, safe_join
from app.schemas.repo import SourceFile

SOURCE_SUFFIXES = (".py", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx")
SKIP_DIRS = frozenset({".git", "node_modules", "dist", "build", ".venv", "venv", "__pycache__"})


def _read_regular(path: Path, max_file_bytes: int) -> str | None:
    """Read a regular (non-symlink) file as UTF-8 with replacement; None if unsuitable."""
    try:
        st = path.lstat()
    except OSError:
        return None
    if not stat.S_ISREG(st.st_mode) or st.st_size > max_file_bytes:
        return None
    try:
        return path.read_bytes().decode("utf-8", errors="replace")
    except OSError:
        return None


def load_sources(
    root: Path, max_files: int, max_file_bytes: int = 512_000
) -> tuple[list[SourceFile], bool]:
    """Walk `root` for code files plus tsconfig.json. Returns (files, truncated)."""
    found: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(
            d
            for d in dirnames
            if d not in SKIP_DIRS and not os.path.islink(os.path.join(dirpath, d))
        )
        rel_dir = Path(dirpath).relative_to(root).as_posix()
        for name in sorted(filenames):
            if name.endswith(SOURCE_SUFFIXES) or name == "tsconfig.json":
                found.append(name if rel_dir == "." else f"{rel_dir}/{name}")
    found.sort()
    truncated = len(found) > max_files
    sources: list[SourceFile] = []
    for rel in found:
        if len(sources) >= max_files:
            break
        text = _read_regular(root / rel, max_file_bytes)
        if text is not None:
            sources.append(SourceFile(path=rel, text=text))
    return sources, truncated


def load_files(root: Path, paths: list[str], max_file_bytes: int = 512_000) -> list[SourceFile]:
    """Load specific files (e.g. base versions of changed files); missing ones are skipped."""
    result: list[SourceFile] = []
    for rel in paths:
        try:
            target = safe_join(root, rel)
        except UnsafePathError:
            continue
        text = _read_regular(target, max_file_bytes)
        if text is not None:
            result.append(SourceFile(path=rel, text=text))
    return result
