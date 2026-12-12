"""Map changed source files to related tests (imports within depth 2, plus naming)."""

from __future__ import annotations

import posixpath
import re
from collections import deque

import networkx as nx

from app.ingestion.classify import is_test_path
from app.schemas.repo import RelatedTest

_PY_TEST_NAME_RE = re.compile(r"^(?:test_(?P<a>.+)|(?P<b>.+)_test)\.py$")
_JS_TEST_NAME_RE = re.compile(r"^(?P<a>.+)\.(?:test|spec)\.(?:js|jsx|ts|tsx|mjs|cjs)$")
_JS_EXTS = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")
_SKIP_STEMS = frozenset({"__init__", "index"})


def _test_target_stem(path: str) -> str | None:
    """The source stem a test file's *name* refers to, if it follows a convention."""
    name = posixpath.basename(path)
    m = _PY_TEST_NAME_RE.match(name)
    if m:
        return m.group("a") or m.group("b")
    m = _JS_TEST_NAME_RE.match(name)
    if m:
        return m.group("a")
    if "__tests__" in path.split("/")[:-1] and name.endswith(_JS_EXTS):
        return posixpath.splitext(name)[0]
    return None


def _same_family(a: str, b: str) -> bool:
    return a.endswith(".py") == b.endswith(".py")


def related_tests(
    changed_sources: list[str],
    changed_paths: set[str],
    graph: nx.DiGraph[str],
    all_paths: set[str],
    max_import_depth: int = 2,
) -> list[RelatedTest]:
    """Related tests per changed source file, each flagged as updated in this PR or not."""
    results: dict[tuple[str, str], RelatedTest] = {}

    for source in changed_sources:
        if source in graph:
            seen = {source}
            queue: deque[tuple[str, int]] = deque([(source, 0)])
            while queue:
                node, depth = queue.popleft()
                if depth >= max_import_depth:
                    continue
                for pred in graph.predecessors(node):
                    if pred in seen:
                        continue
                    seen.add(pred)
                    queue.append((pred, depth + 1))
                    if graph.nodes[pred].get("kind") == "file" and is_test_path(pred):
                        results[(pred, source)] = RelatedTest(
                            path=pred,
                            for_file=source,
                            reason="imports",
                            updated=pred in changed_paths,
                        )

    stems: dict[str, list[str]] = {}
    for source in changed_sources:
        stem = posixpath.splitext(posixpath.basename(source))[0]
        if stem not in _SKIP_STEMS:
            stems.setdefault(stem, []).append(source)
    for test in sorted(all_paths):
        if not is_test_path(test):
            continue
        target = _test_target_stem(test)
        if target is None:
            continue
        for source in stems.get(target, []):
            if _same_family(test, source) and (test, source) not in results:
                results[(test, source)] = RelatedTest(
                    path=test, for_file=source, reason="naming", updated=test in changed_paths
                )
    return sorted(results.values(), key=lambda r: (r.for_file, r.path))
