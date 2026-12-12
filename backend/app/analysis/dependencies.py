"""Dependency manifest/lockfile diff (npm + PyPI). Pure: inputs are file texts."""

from __future__ import annotations

import json
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

from app.schemas.deps import ChangeType, DependencyChange, Ecosystem

NPM_MANIFEST = "package.json"
NPM_LOCKS = frozenset({"package-lock.json", "npm-shrinkwrap.json"})
PY_MANIFEST = "pyproject.toml"
PY_LOCKS = frozenset({"poetry.lock", "uv.lock"})
_REQUIREMENTS_RE = re.compile(r"^requirements[\w.-]*\.(txt|in)$")
_DEV_REQ_RE = re.compile(r"(dev|test|lint|doc|ci)", re.IGNORECASE)
SUPPORTED_NAMES = frozenset({NPM_MANIFEST, *NPM_LOCKS, PY_MANIFEST, *PY_LOCKS})
UNSUPPORTED_DEP_FILES = frozenset(
    {"yarn.lock", "pnpm-lock.yaml", "Pipfile", "Pipfile.lock", "setup.py", "setup.cfg"}
)
_PEP508_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(\[[^\]]*\])?\s*(.*)$")
_PINNED = re.compile(r"^==\s*([^\s,;]+)$")


def is_supported_dependency_file(path: str) -> bool:
    name = PurePosixPath(path).name
    return name in SUPPORTED_NAMES or bool(_REQUIREMENTS_RE.match(name))


def is_unsupported_dependency_file(path: str) -> bool:
    return PurePosixPath(path).name in UNSUPPORTED_DEP_FILES


def normalize_pypi(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


@dataclass
class DirectDep:
    spec: str
    is_dev: bool
    manifest_path: str


@dataclass
class LockedDep:
    version: str
    is_dev: bool
    lockfile_path: str


@dataclass
class EcosystemState:
    direct: dict[str, DirectDep] = field(default_factory=dict)
    locked: dict[str, LockedDep] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


# --- parsers ------------------------------------------------------------------------------


def parse_package_json(text: str, path: str) -> dict[str, DirectDep]:
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("package.json is not an object")
    out: dict[str, DirectDep] = {}
    for section, dev in (
        ("dependencies", False),
        ("optionalDependencies", False),
        ("peerDependencies", False),
        ("devDependencies", True),
    ):
        deps = data.get(section) or {}
        if isinstance(deps, dict):
            for name, spec in deps.items():
                if isinstance(name, str) and name not in out:
                    out[name] = DirectDep(str(spec)[:200], dev, path)
    return out


def _npm_name_from_key(key: str) -> str | None:
    marker = "node_modules/"
    idx = key.rfind(marker)
    return key[idx + len(marker) :] if idx >= 0 else None


def parse_package_lock(text: str, path: str) -> dict[str, LockedDep]:
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("lockfile is not an object")
    out: dict[str, LockedDep] = {}
    packages = data.get("packages")
    if isinstance(packages, dict):  # lockfileVersion 2/3
        for key, meta in packages.items():
            name = _npm_name_from_key(key) if key else None
            if not name or not isinstance(meta, dict) or meta.get("link"):
                continue
            # Keep the hoisted (shortest key) entry when a package is nested several times.
            if name in out and key.count("node_modules/") > 1:
                continue
            version = meta.get("version")
            if isinstance(version, str):
                out[name] = LockedDep(version, bool(meta.get("dev")), path)
        return out

    def walk(deps: Any) -> None:  # lockfileVersion 1
        if not isinstance(deps, dict):
            return
        for name, meta in deps.items():
            if isinstance(meta, dict) and isinstance(meta.get("version"), str):
                out.setdefault(name, LockedDep(meta["version"], bool(meta.get("dev")), path))
                walk(meta.get("dependencies"))

    walk(data.get("dependencies"))
    return out


def _pep508(requirement: str) -> tuple[str, str] | None:
    req = requirement.split(";", 1)[0].strip()
    if not req or req.startswith(("-", "#", "git+", "http:", "https:", "file:", ".")):
        return None
    match = _PEP508_NAME.match(req)
    if not match:
        return None
    return normalize_pypi(match.group(1)), match.group(3).strip()


def parse_requirements(text: str, path: str) -> tuple[dict[str, DirectDep], dict[str, LockedDep]]:
    is_dev = bool(_DEV_REQ_RE.search(PurePosixPath(path).name))
    direct: dict[str, DirectDep] = {}
    locked: dict[str, LockedDep] = {}
    for raw in text.splitlines():
        line = raw.split(" #", 1)[0].strip()
        if not line or line.startswith("#"):
            continue
        parsed = _pep508(line)
        if parsed is None:
            continue
        name, spec = parsed
        direct[name] = DirectDep(spec[:200], is_dev, path)
        pinned = _PINNED.match(spec)
        if pinned:
            locked[name] = LockedDep(pinned.group(1), is_dev, path)
    return direct, locked


def parse_pyproject(text: str, path: str) -> dict[str, DirectDep]:
    data = tomllib.loads(text)
    out: dict[str, DirectDep] = {}

    def add(name: str, spec: str, dev: bool) -> None:
        key = normalize_pypi(name)
        if key != "python" and key not in out:
            out[key] = DirectDep(spec[:200], dev, path)

    project = data.get("project") or {}
    for req in project.get("dependencies") or []:
        if isinstance(req, str) and (parsed := _pep508(req)):
            add(parsed[0], parsed[1], False)
    for group in (project.get("optional-dependencies") or {}).values():
        for req in group or []:
            if isinstance(req, str) and (parsed := _pep508(req)):
                add(parsed[0], parsed[1], True)
    for group in (data.get("dependency-groups") or {}).values():
        for req in group or []:
            if isinstance(req, str) and (parsed := _pep508(req)):
                add(parsed[0], parsed[1], True)

    poetry = (data.get("tool") or {}).get("poetry") or {}

    def poetry_section(deps: Any, dev: bool) -> None:
        if isinstance(deps, dict):
            for name, spec in deps.items():
                version = spec.get("version", "") if isinstance(spec, dict) else str(spec)
                add(name, str(version), dev)

    poetry_section(poetry.get("dependencies"), False)
    poetry_section(poetry.get("dev-dependencies"), True)
    for group in (poetry.get("group") or {}).values():
        if isinstance(group, dict):
            poetry_section(group.get("dependencies"), True)
    return out


def parse_toml_lock(text: str, path: str) -> dict[str, LockedDep]:
    data = tomllib.loads(text)
    out: dict[str, LockedDep] = {}
    for pkg in data.get("package") or []:
        if isinstance(pkg, dict) and isinstance(pkg.get("name"), str):
            version = pkg.get("version")
            if isinstance(version, str):
                category = pkg.get("category")
                out[normalize_pypi(pkg["name"])] = LockedDep(version, category == "dev", path)
    return out


# --- state + diff -------------------------------------------------------------------------


def _ecosystem_of(path: str) -> Ecosystem | None:
    name = PurePosixPath(path).name
    if name == NPM_MANIFEST or name in NPM_LOCKS:
        return "npm"
    if name == PY_MANIFEST or name in PY_LOCKS or _REQUIREMENTS_RE.match(name):
        return "pypi"
    return None


def build_state(files: dict[str, str]) -> dict[Ecosystem, EcosystemState]:
    """Parse manifest/lockfile texts (path → text) into per-ecosystem dependency state."""
    states: dict[Ecosystem, EcosystemState] = {"npm": EcosystemState(), "pypi": EcosystemState()}
    for path in sorted(files):
        eco = _ecosystem_of(path)
        if eco is None:
            continue
        state, text, name = states[eco], files[path], PurePosixPath(path).name
        try:
            if name == NPM_MANIFEST:
                for k, v in parse_package_json(text, path).items():
                    state.direct.setdefault(k, v)
            elif name in NPM_LOCKS:
                for k, lv in parse_package_lock(text, path).items():
                    state.locked.setdefault(k, lv)
            elif name == PY_MANIFEST:
                for k, v in parse_pyproject(text, path).items():
                    state.direct.setdefault(k, v)
            elif name in PY_LOCKS:
                for k, lv in parse_toml_lock(text, path).items():
                    state.locked.setdefault(k, lv)
            else:
                direct, locked = parse_requirements(text, path)
                for k, v in direct.items():
                    state.direct.setdefault(k, v)
                for k, lv in locked.items():
                    state.locked.setdefault(k, lv)
        except (ValueError, tomllib.TOMLDecodeError) as exc:
            state.errors.append(f"{path}: could not be parsed ({type(exc).__name__})")
    return states


def _version_key(version: str) -> tuple[tuple[int, str], ...]:
    parts = re.findall(r"\d+|[A-Za-z]+", version)
    return tuple((int(p), "") if p.isdigit() else (-1, p) for p in parts)


def _compare(old: str, new: str) -> ChangeType:
    if _version_key(new) > _version_key(old):
        return "upgraded"
    if _version_key(new) < _version_key(old):
        return "downgraded"
    return "changed_spec"


def diff_dependencies(
    base_files: dict[str, str], head_files: dict[str, str]
) -> tuple[list[DependencyChange], list[str]]:
    """Dependency changes between base and head manifest/lockfile texts, plus parse notes."""
    base, head = build_state(base_files), build_state(head_files)
    changes: list[DependencyChange] = []
    notes: list[str] = []
    for eco in ("npm", "pypi"):
        b, h = base[eco], head[eco]
        notes.extend(dict.fromkeys([*h.errors, *(e for e in b.errors if e not in h.errors)]))
        names = set(b.direct) | set(h.direct) | set(b.locked) | set(h.locked)
        for name in sorted(names):
            bd, hd = b.direct.get(name), h.direct.get(name)
            bl, hl = b.locked.get(name), h.locked.get(name)
            old_v = bl.version if bl else (bd.spec if bd else None)
            new_v = hl.version if hl else (hd.spec if hd else None)
            in_base, in_head = bool(bd or bl), bool(hd or hl)
            change: ChangeType
            if in_head and not in_base:
                change = "added"
            elif in_base and not in_head:
                change = "removed"
            elif bl and hl and bl.version != hl.version:
                change = _compare(bl.version, hl.version)
            elif ((bd.spec if bd else None) != (hd.spec if hd else None) and not (bl and hl)) or (
                bd and hd and bd.spec != hd.spec
            ):
                change = "changed_spec"
            elif bool(bd) != bool(hd):
                change = "changed_spec"  # became direct / transitive
            else:
                continue
            direct = hd or bd
            locked = hl or bl
            changes.append(
                DependencyChange(
                    ecosystem=eco,
                    name=name,
                    old_version=old_v,
                    new_version=new_v,
                    change_type=change,
                    manifest_path=direct.manifest_path if direct else None,
                    lockfile_path=locked.lockfile_path if locked else None,
                    is_direct=direct is not None,
                    is_dev=(direct.is_dev if direct else bool(locked and locked.is_dev)),
                )
            )
    return changes, notes
