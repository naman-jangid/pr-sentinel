"""Import graph: nodes are repo files plus `pkg:` nodes; edge A -> B when A imports B."""

from __future__ import annotations

import networkx as nx

from app.analysis import imports_js, imports_python
from app.ingestion.classify import detect_language
from app.schemas.repo import GraphStats, SourceFile

PY_EXTS = (".py",)
JS_EXTS = (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts")
TSCONFIG_NAME = "tsconfig.json"


def is_graph_source(path: str) -> bool:
    return path.endswith(PY_EXTS + JS_EXTS)


def is_package_node(node: str) -> bool:
    return node.startswith("pkg:")


def build_graph(
    sources: list[SourceFile], max_files: int = 5000
) -> tuple[nx.DiGraph[str], GraphStats]:
    """Build the import graph. Files beyond `max_files` (sorted by path) are dropped."""
    code = sorted((s for s in sources if is_graph_source(s.path)), key=lambda s: s.path)
    tsconfigs = {s.path: s.text for s in sources if s.path.rsplit("/", 1)[-1] == TSCONFIG_NAME}
    stats = GraphStats()
    if len(code) > max_files:
        code = code[:max_files]
        stats.truncated = True

    paths = [s.path for s in code]
    py_index = imports_python.build_index(paths)
    js_index = imports_js.build_index(paths, tsconfigs)

    graph: nx.DiGraph[str] = nx.DiGraph()
    for s in code:
        graph.add_node(s.path, kind="file")

    for s in code:
        lang = detect_language(s.path) or "other"
        if s.path.endswith(PY_EXTS):
            targets, ok = imports_python.extract_imports(s.path, s.text, py_index)
            if not ok:
                stats.parse_failures += 1
                continue
        else:
            targets = imports_js.extract_imports(s.path, s.text, js_index)
        stats.files_parsed += 1
        stats.languages[lang] = stats.languages.get(lang, 0) + 1
        for target in targets:
            if is_package_node(target) and target not in graph:
                graph.add_node(target, kind="package")
            graph.add_edge(s.path, target)
    stats.edges = graph.number_of_edges()
    return graph, stats
