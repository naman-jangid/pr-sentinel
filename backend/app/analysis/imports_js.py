"""JS/TS import extraction (regex based, literal specifiers only) and resolution."""

from __future__ import annotations

import json
import posixpath
import re
from collections.abc import Iterable
from dataclasses import dataclass, field

NPM_PREFIX = "pkg:npm:"
JS_EXTENSIONS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")
_JS_TO_TS = {".js": (".ts", ".tsx"), ".jsx": (".tsx",), ".mjs": (".mts",), ".cjs": (".cts",)}
_NODE_BUILTINS = frozenset(
    {"assert", "buffer", "child_process", "cluster", "crypto", "dgram", "dns", "events", "fs"}
    | {"http", "http2", "https", "module", "net", "os", "path", "perf_hooks", "process"}
    | {"querystring", "readline", "stream", "string_decoder", "timers", "tls", "tty", "url"}
    | {"util", "v8", "vm", "worker_threads", "zlib"}
)
_NPM_NAME_RE = re.compile(r"^(?:@[a-z0-9][a-z0-9._~-]*/)?[a-z0-9][a-z0-9._~-]*$", re.IGNORECASE)

_STRIP_RE = re.compile(
    r"""("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`)|(/\*.*?\*/|//[^\n]*)""",
    re.DOTALL,
)
_SPEC_PATTERNS = (
    re.compile(r"""\b(?:import|export)\s+(?:type\s+)?[\w*${}\s,]*?\bfrom\s*['"]([^'"\n]+)['"]"""),
    re.compile(r"""\bimport\s*['"]([^'"\n]+)['"]"""),
    re.compile(r"""\brequire\s*\(\s*['"]([^'"\n]+)['"]\s*\)"""),
    re.compile(r"""\bimport\s*\(\s*['"]([^'"\n]+)['"]\s*\)"""),
)


@dataclass(frozen=True)
class TsConfig:
    directory: str  # repo-relative directory of the tsconfig ("" for root)
    base_url: str  # repo-relative, "" for root
    paths: dict[str, list[str]]
    explicit_base: bool = False


@dataclass(frozen=True)
class JsIndex:
    paths: frozenset[str]
    tsconfigs: list[TsConfig] = field(default_factory=list)


def strip_comments(text: str) -> str:
    def repl(m: re.Match[str]) -> str:
        if m.group(1) is not None:
            return m.group(1)
        return re.sub(r"[^\n]", " ", m.group(2))

    return _STRIP_RE.sub(repl, text)


def extract_specifiers(text: str) -> list[str]:
    stripped = strip_comments(text)
    found: dict[str, None] = {}
    for pattern in _SPEC_PATTERNS:
        for m in pattern.finditer(stripped):
            found.setdefault(m.group(1), None)
    return list(found)


def parse_tsconfig(path: str, text: str) -> TsConfig | None:
    try:
        data = json.loads(re.sub(r",(\s*[}\]])", r"\1", strip_comments(text)))
    except (ValueError, RecursionError):
        return None
    if not isinstance(data, dict):
        return None
    options = data.get("compilerOptions")
    if not isinstance(options, dict):
        return None
    raw_paths = options.get("paths")
    paths: dict[str, list[str]] = {}
    if isinstance(raw_paths, dict):
        for key, value in raw_paths.items():
            if isinstance(key, str) and isinstance(value, list):
                paths[key] = [v for v in value if isinstance(v, str)]
    base = options.get("baseUrl")
    directory = posixpath.dirname(path)
    if isinstance(base, str):
        base_url = posixpath.normpath(posixpath.join(directory, base))
        base_url = "" if base_url == "." else base_url
    else:
        base_url = directory
    if not paths and not isinstance(base, str):
        return None
    return TsConfig(
        directory=directory, base_url=base_url, paths=paths, explicit_base=isinstance(base, str)
    )


def build_index(paths: Iterable[str], tsconfigs: dict[str, str] | None = None) -> JsIndex:
    parsed = []
    for p, text in (tsconfigs or {}).items():
        cfg = parse_tsconfig(p, text)
        if cfg is not None:
            parsed.append(cfg)
    parsed.sort(key=lambda c: len(c.directory), reverse=True)  # nearest ancestor first
    return JsIndex(paths=frozenset(paths), tsconfigs=parsed)


def _try_file(candidate: str, paths: frozenset[str]) -> str | None:
    candidate = posixpath.normpath(candidate)
    if candidate in paths:
        return candidate
    stem, ext = posixpath.splitext(candidate)
    for alt in _JS_TO_TS.get(ext, ()):
        if stem + alt in paths:
            return stem + alt
    for ext in JS_EXTENSIONS:
        if candidate + ext in paths:
            return candidate + ext
    for ext in JS_EXTENSIONS:
        idx = f"{candidate}/index{ext}"
        if idx in paths:
            return idx
    return None


def _match_alias(spec: str, pattern: str) -> str | None:
    """Return the wildcard capture if `spec` matches the tsconfig path pattern."""
    if "*" not in pattern:
        return "" if spec == pattern else None
    prefix, _, suffix = pattern.partition("*")
    if spec.startswith(prefix) and spec.endswith(suffix) and len(spec) >= len(prefix + suffix):
        return spec[len(prefix) : len(spec) - len(suffix)]
    return None


def _package_name(spec: str) -> str | None:
    if spec.startswith("node:"):
        return None
    parts = spec.split("/")
    name = "/".join(parts[:2]) if spec.startswith("@") else parts[0]
    if name in _NODE_BUILTINS or not _NPM_NAME_RE.match(name):
        return None
    return name


def resolve_specifier(path: str, spec: str, index: JsIndex) -> str | None:
    """Return a repo file path, a `pkg:npm:<name>` node, or None (ignored)."""
    if spec.startswith(("./", "../")) or spec in (".", ".."):
        return _try_file(posixpath.join(posixpath.dirname(path), spec), index.paths)
    for cfg in index.tsconfigs:
        if cfg.directory and not path.startswith(cfg.directory + "/"):
            continue
        for pattern, targets in cfg.paths.items():
            capture = _match_alias(spec, pattern)
            if capture is None:
                continue
            for target in targets:
                resolved = _try_file(
                    posixpath.join(cfg.base_url, target.replace("*", capture)), index.paths
                )
                if resolved is not None:
                    return resolved
            return None  # matched an alias but nothing in the repo: not an npm package
        if cfg.explicit_base:
            hit = _try_file(posixpath.join(cfg.base_url, spec), index.paths)
            if hit is not None:
                return hit
        break
    name = _package_name(spec)
    return f"{NPM_PREFIX}{name}" if name else None


def extract_imports(path: str, text: str, index: JsIndex) -> list[str]:
    targets: set[str] = set()
    for spec in extract_specifiers(text):
        resolved = resolve_specifier(path, spec, index)
        if resolved is not None and resolved != path:
            targets.add(resolved)
    return sorted(targets)
