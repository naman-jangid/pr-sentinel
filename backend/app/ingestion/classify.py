"""Path-based classification of changed files (language, tests, generated, manifests)."""

from __future__ import annotations

import re
from pathlib import PurePosixPath

_LANGUAGES = {
    ".py": "python",
    ".pyi": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".mts": "typescript",
    ".cts": "typescript",
    ".go": "go",
    ".java": "java",
    ".kt": "kotlin",
    ".rb": "ruby",
    ".php": "php",
    ".rs": "rust",
    ".cs": "csharp",
    ".sql": "sql",
    ".sh": "shell",
    ".yml": "yaml",
    ".yaml": "yaml",
    ".json": "json",
    ".toml": "toml",
    ".md": "markdown",
    ".tf": "terraform",
}
_NAMED_LANGUAGES = {"Dockerfile": "dockerfile", "Makefile": "make"}

MANIFESTS = frozenset(
    {
        "package.json",
        "pyproject.toml",
        "setup.py",
        "setup.cfg",
        "Pipfile",
        "go.mod",
        "pom.xml",
        "build.gradle",
        "build.gradle.kts",
        "Cargo.toml",
        "Gemfile",
        "composer.json",
    }
)
_REQUIREMENTS_RE = re.compile(r"^requirements[\w.-]*\.(txt|in)$")
LOCKFILES = frozenset(
    {
        "package-lock.json",
        "npm-shrinkwrap.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "poetry.lock",
        "uv.lock",
        "Pipfile.lock",
        "go.sum",
        "Cargo.lock",
        "Gemfile.lock",
        "composer.lock",
    }
)

_TEST_DIRS = frozenset({"test", "tests", "__tests__", "spec", "specs", "testing"})
_TEST_FILE_RE = re.compile(
    r"(^test_.+\.py$)|(.+_test\.(py|go)$)|(.+\.(test|spec)\.(js|jsx|ts|tsx|mjs|cjs)$)|(^conftest\.py$)"
)
_GENERATED_DIRS = frozenset({"dist", "build", "vendor", "node_modules", ".next", "__generated__"})
_GENERATED_FILE_RE = re.compile(r"(\.min\.(js|css)$)|(\.map$)|(_pb2(_grpc)?\.py$)|(\.generated\.)")


def detect_language(path: str) -> str | None:
    p = PurePosixPath(path)
    if p.name in _NAMED_LANGUAGES:
        return _NAMED_LANGUAGES[p.name]
    return _LANGUAGES.get(p.suffix.lower())


def is_test_path(path: str) -> bool:
    p = PurePosixPath(path)
    if any(part.lower() in _TEST_DIRS for part in p.parts[:-1]):
        return True
    return bool(_TEST_FILE_RE.search(p.name))


def is_generated_path(path: str) -> bool:
    p = PurePosixPath(path)
    if any(part in _GENERATED_DIRS for part in p.parts[:-1]):
        return True
    return bool(_GENERATED_FILE_RE.search(p.name))


def is_manifest_path(path: str) -> bool:
    name = PurePosixPath(path).name
    return name in MANIFESTS or bool(_REQUIREMENTS_RE.match(name))


def is_lockfile_path(path: str) -> bool:
    return PurePosixPath(path).name in LOCKFILES
