"""Blast radius: reverse dependents, symbol diff, stale dependents, related tests (SPEC 6.3)."""

from __future__ import annotations

import re
from collections import deque

import networkx as nx

from app.analysis.graph import build_graph, is_graph_source, is_package_node
from app.analysis.sensitive_paths import categories_for_path, sensitive_files
from app.analysis.symbols import diff_symbols
from app.analysis.tests_map import related_tests
from app.ingestion.classify import detect_language, is_test_path
from app.schemas.pr import ChangedFile
from app.schemas.repo import (
    BlastRadius,
    ChangedSymbol,
    Dependent,
    SensitiveCategory,
    SourceFile,
    StaleDependent,
)

_STOPLIST = frozenset({"id", "name", "data", "value", "get", "set", "run"})
_MIN_SYMBOL_LEN = 3
_SOURCE_LANGUAGES = frozenset({"python", "javascript", "typescript"})


def _symbol_pattern(symbol: str) -> re.Pattern[str] | None:
    """Regex for references to a symbol, or None if the name is too generic to match safely."""
    leaf = symbol.rsplit(".", 1)[-1]
    if len(leaf) < _MIN_SYMBOL_LEN or leaf.lower() in _STOPLIST:
        return None
    if "." in symbol:
        return re.compile(rf"\.{re.escape(leaf)}\b")
    return re.compile(rf"(?<![\w.]){re.escape(leaf)}\b|\.{re.escape(leaf)}\b")


def _references(text: str, symbols: list[str]) -> dict[str, list[int]]:
    patterns = {s: p for s in symbols if (p := _symbol_pattern(s)) is not None}
    found: dict[str, list[int]] = {}
    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.lstrip()
        if stripped.startswith(("#", "//", "*", "/*")):
            continue
        for symbol, pattern in patterns.items():
            if pattern.search(line):
                found.setdefault(symbol, []).append(lineno)
    return found


def _reverse_bfs(
    graph: nx.DiGraph[str], start: str, max_depth: int
) -> dict[str, tuple[int, list[str]]]:
    """Dependents of `start` -> (depth, via_path [dependent, ..., start])."""
    parents: dict[str, str] = {}
    depths = {start: 0}
    queue: deque[str] = deque([start])
    while queue:
        node = queue.popleft()
        if depths[node] >= max_depth:
            continue
        for pred in sorted(graph.predecessors(node)):
            if pred in depths or is_package_node(pred):
                continue
            depths[pred] = depths[node] + 1
            parents[pred] = node
            queue.append(pred)
    result: dict[str, tuple[int, list[str]]] = {}
    for node, depth in depths.items():
        if node == start:
            continue
        chain = [node]
        while chain[-1] != start:
            chain.append(parents[chain[-1]])
        result[node] = (depth, chain)
    return result


def compute_blast_radius(
    head_sources: list[SourceFile],
    base_sources_of_changed_files: list[SourceFile],
    changed_files: list[ChangedFile],
    sensitive_categories: list[SensitiveCategory],
    max_depth: int = 4,
    max_files: int = 5000,
) -> BlastRadius:
    head_text = {s.path: s.text for s in head_sources}
    base_text = {s.path: s.text for s in base_sources_of_changed_files}
    notes = ["Reachability is import-level, not call-graph."]

    # Removed files (and the old path of renames) stay in the graph via their base text so that
    # their importers are found as dependents.
    graph_sources = list(head_sources)
    old_paths: dict[
        str, str
    ] = {}  # old path of a removed/renamed file -> its head path ("" if gone)
    for cf in changed_files:
        old = cf.path if cf.status == "removed" else cf.previous_path
        if old and old not in head_text and old in base_text:
            graph_sources.append(SourceFile(path=old, text=base_text[old]))
            old_paths[old] = "" if cf.status == "removed" else cf.path

    graph, stats = build_graph(graph_sources, max_files)
    if stats.truncated:
        notes.append(f"Import graph truncated at {max_files} files; dependents may be incomplete.")
    if stats.parse_failures:
        notes.append(f"{stats.parse_failures} file(s) could not be parsed and are missing edges.")

    changed_paths = {cf.path for cf in changed_files}
    changed_nodes = sorted(
        {p for p in changed_paths | set(old_paths) if p in graph and not is_package_node(p)}
    )
    # Files that are a "changed file" in the PR sense (head side) for the stale exclusion.
    pr_changed = changed_paths

    # Symbol diff.
    changed_symbols: list[ChangedSymbol] = []
    symbols_by_node: dict[str, list[ChangedSymbol]] = {}
    js_diffed = False
    for cf in changed_files:
        if cf.status == "added" or cf.is_binary or not is_graph_source(cf.path):
            continue
        base_path = cf.previous_path or cf.path
        before = base_text.get(base_path)
        after = head_text.get(cf.path) if cf.status != "removed" else None
        if before is None:
            notes.append(f"Base version of {base_path} unavailable; symbol diff skipped.")
            continue
        if not cf.path.endswith(".py"):
            js_diffed = True
        diff = [d for d in diff_symbols(cf.path, before, after)]
        changed_symbols.extend(diff)
        symbols_by_node.setdefault(base_path if base_path in old_paths else cf.path, []).extend(
            diff
        )
        if base_path != cf.path:
            symbols_by_node.setdefault(cf.path, []).extend(diff)
    if js_diffed:
        notes.append("JS/TS symbol diff is best-effort (exported names only).")

    # Dependents.
    best: dict[str, Dependent] = {}
    for node in changed_nodes:
        for dep, (depth, chain) in _reverse_bfs(graph, node, max_depth).items():
            if dep in pr_changed:
                continue
            current = best.get(dep)
            if current is None or depth < current.depth:
                best[dep] = Dependent(
                    path=dep,
                    depth=depth,
                    via_path=chain,
                    is_test=is_test_path(dep),
                    sensitive_categories=[
                        c.name for c in categories_for_path(dep, sensitive_categories)
                    ],
                )
    dependents = sorted(best.values(), key=lambda d: (d.depth, d.path))

    # Stale dependents: direct importers that still reference removed/changed symbols.
    stale: list[StaleDependent] = []
    for node in changed_nodes:
        impacted = [
            s.name
            for s in symbols_by_node.get(node, [])
            if s.change in ("removed", "signature_changed")
        ]
        if not impacted:
            continue
        for importer in sorted(graph.predecessors(node)):
            if is_package_node(importer) or importer in pr_changed:
                continue
            text = head_text.get(importer)
            if text is None:
                continue
            refs = _references(text, impacted)
            if refs:
                stale.append(
                    StaleDependent(
                        path=importer,
                        imports_from=node,
                        symbols=sorted(refs),
                        lines=sorted({n for lines in refs.values() for n in lines}),
                        is_test=is_test_path(importer),
                        sensitive_categories=[
                            c.name for c in categories_for_path(importer, sensitive_categories)
                        ],
                    )
                )
    stale.sort(key=lambda s: (s.path, s.imports_from))

    # Related tests and untested changes.
    changed_sources = sorted(
        cf.path
        for cf in changed_files
        if cf.status != "removed"
        and cf.path in graph
        and not is_test_path(cf.path)
        and detect_language(cf.path) in _SOURCE_LANGUAGES
    )
    all_files = {n for n, d in graph.nodes(data=True) if d.get("kind") == "file"}
    tests = related_tests(changed_sources, changed_paths, graph, all_files)
    updated_for = {t.for_file for t in tests if t.updated}
    untested = [p for p in changed_sources if p not in updated_for]

    # Sensitive files among the changed files (tests excluded).
    sensitive = sensitive_files(
        [cf.path for cf in changed_files if not is_test_path(cf.path)], sensitive_categories
    )

    package_importers: dict[str, list[str]] = {}
    for node, data in graph.nodes(data=True):
        if data.get("kind") == "package":
            package_importers[node.removeprefix("pkg:")] = sorted(graph.predecessors(node))

    return BlastRadius(
        changed_nodes=changed_nodes,
        dependents=dependents,
        changed_symbols=changed_symbols,
        stale_dependents=stale,
        related_tests=tests,
        untested_changes=untested,
        sensitive_files=sensitive,
        package_importers=dict(sorted(package_importers.items())),
        graph_stats=stats,
        notes=notes,
    )
