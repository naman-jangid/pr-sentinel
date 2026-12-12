"""Python import extraction with resolution to repository files (pure, `ast` based)."""

from __future__ import annotations

import ast
import posixpath
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field

PYPI_PREFIX = "pkg:pypi:"


@dataclass(frozen=True)
class PythonIndex:
    """Lookup tables used to resolve imports against the repository's own files."""

    paths: frozenset[str]
    module_map: dict[str, str] = field(default_factory=dict)  # dotted module -> file path
    local_tops: frozenset[str] = frozenset()  # top-level names that belong to the repo


def detect_roots(paths: Iterable[str]) -> list[str]:
    """Import roots: repo root, `src/`, and the parent of every top-level package directory."""
    path_set = set(paths)
    roots: set[str] = {""}
    if any(p.startswith("src/") for p in path_set):
        roots.add("src")
    for p in path_set:
        if not p.endswith("/__init__.py") and p != "__init__.py":
            continue
        pkg_dir = posixpath.dirname(p)
        while pkg_dir:
            parent = posixpath.dirname(pkg_dir)
            if parent and f"{parent}/__init__.py" in path_set:
                pkg_dir = parent
            else:
                break
        if pkg_dir:
            roots.add(posixpath.dirname(pkg_dir))
    return sorted(roots, key=lambda r: (r != "", r))


def build_index(paths: Iterable[str]) -> PythonIndex:
    py_paths = sorted(p for p in paths if p.endswith(".py"))
    path_set = frozenset(py_paths)
    module_map: dict[str, str] = {}
    for root in detect_roots(py_paths):
        prefix = f"{root}/" if root else ""
        for p in py_paths:
            if not p.startswith(prefix):
                continue
            rel = p[len(prefix) :][: -len(".py")]
            parts = rel.split("/")
            if parts[-1] == "__init__":
                parts = parts[:-1]
            if not parts:
                continue
            module_map.setdefault(".".join(parts), p)
    local_tops = frozenset(name.split(".")[0] for name in module_map)
    return PythonIndex(paths=path_set, module_map=module_map, local_tops=local_tops)


def _longest_prefix(dotted: str, module_map: dict[str, str]) -> str | None:
    parts = dotted.split(".")
    for i in range(len(parts), 0, -1):
        hit = module_map.get(".".join(parts[:i]))
        if hit is not None:
            return hit
    return None


def _resolve_relative(base_dir: str, dotted: str, paths: frozenset[str]) -> str | None:
    rel = posixpath.join(base_dir, *dotted.split(".")) if dotted else base_dir
    candidates = (f"{rel}.py", f"{rel}/__init__.py") if rel else ("__init__.py",)
    for cand in candidates:
        if cand in paths:
            return cand
    return None


def _external(top: str, index: PythonIndex) -> str | None:
    if not top or top in sys.stdlib_module_names or top in index.local_tops:
        return None
    return f"{PYPI_PREFIX}{top}"


def extract_imports(path: str, text: str, index: PythonIndex) -> tuple[list[str], bool]:
    """Return (targets, parsed_ok). Targets are repo file paths or `pkg:pypi:<name>` nodes."""
    try:
        tree = ast.parse(text, filename=path)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return [], False

    targets: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                hit = _longest_prefix(alias.name, index.module_map)
                if hit is not None:
                    targets.add(hit)
                else:
                    ext = _external(alias.name.split(".")[0], index)
                    if ext:
                        targets.add(ext)
        elif isinstance(node, ast.ImportFrom):
            _handle_from(node, path, index, targets)
    targets.discard(path)
    return sorted(targets), True


def _handle_from(node: ast.ImportFrom, path: str, index: PythonIndex, targets: set[str]) -> None:
    module = node.module or ""
    names = [a.name for a in node.names]
    submodules: list[str] = []
    if node.level == 0:
        if not module:
            return
        base_hit = _longest_prefix(module, index.module_map)
        for n in names:
            sub = index.module_map.get(f"{module}.{n}")
            if sub is not None:
                submodules.append(sub)
        if base_hit is None:
            ext = _external(module.split(".")[0], index)
            if ext:
                targets.add(ext)
            targets.update(submodules)
            return
    else:
        base_dir = posixpath.dirname(path)
        for _ in range(node.level - 1):
            base_dir = posixpath.dirname(base_dir)
        if module:
            base_hit = _resolve_relative(base_dir, module, index.paths)
        else:
            init = posixpath.join(base_dir, "__init__.py")
            base_hit = init if init in index.paths else None
        for n in names:
            dotted = f"{module}.{n}" if module else n
            sub = _resolve_relative(base_dir, dotted, index.paths)
            if sub is not None:
                submodules.append(sub)
    targets.update(submodules)
    if base_hit is not None and len(submodules) < len(names):
        targets.add(base_hit)
