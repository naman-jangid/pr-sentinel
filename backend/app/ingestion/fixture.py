"""Synthetic fixture PRs (decision D8).

A scenario directory contains `scenario.json`, `base/` and `head/`. It is materialised as a
temporary git repository with two commits (base → head) and then fetched into the workspace
with the same hardened git path used for GitHub, so scanners and diffing behave identically.

Synthetic secrets are never stored literally in the repository: files contain placeholders
like `__PRS_SYNTHETIC_AWS_ACCESS_KEY_ID__` that are replaced at materialisation time with
deterministic, obviously fake, correctly shaped values.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import shutil
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from app.ingestion.errors import IngestionError
from app.ingestion.git import run_git
from app.ingestion.workspace import BASE_REF, HEAD_REF, WorkspaceDirs
from app.schemas.pr import PRMetadata

SCENARIO_KEY_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_PLACEHOLDER_RE = re.compile(r"__PRS_SYNTHETIC_([A-Z0-9_]+)__")
_FIXED_DATE = "2026-01-01T00:00:00+00:00"
_MAX_SUBSTITUTION_FILE_BYTES = 512 * 1024


class FixturePR(BaseModel):
    title: str
    body: str = ""
    author: str = "fixture-author"
    base_ref: str = "main"
    head_ref: str = "feature"
    labels: list[str] = Field(default_factory=list)


class FixtureScenario(BaseModel):
    key: str
    title: str
    description: str
    demo: bool = False  # shown on the demo page
    pr: FixturePR
    simulated: list[str] = Field(default_factory=list)  # what is simulated, shown in the UI


def _synthetic_value(kind: str, seed: str) -> str:
    digest = hashlib.sha256(f"pr-sentinel-fixture:{seed}:{kind}".encode()).digest()
    if kind == "AWS_ACCESS_KEY_ID":
        return "AKIA" + base64.b32encode(digest).decode()[:16]
    if kind == "AWS_SECRET_ACCESS_KEY":
        return base64.b64encode(digest + digest[:12]).decode()[:40]
    if kind == "GENERIC_TOKEN":
        return digest.hex()[:40]
    raise IngestionError("fixture_invalid", f"unknown synthetic value kind: {kind}")


def scenarios_root(root: Path) -> Path:
    if not root.is_dir():
        raise IngestionError("fixtures_unavailable", f"fixtures directory not found: {root}")
    return root


def list_scenarios(root: Path) -> list[FixtureScenario]:
    if not root.is_dir():
        return []
    scenarios = []
    for path in sorted(root.iterdir()):
        if (path / "scenario.json").is_file():
            scenarios.append(load_scenario(root, path.name))
    return scenarios


def load_scenario_dir(root: Path, key: str) -> Path:
    """The validated directory of a scenario (for fixture registry.json and packages/)."""
    return scenarios_root(root) / load_scenario(root, key).key


def load_scenario(root: Path, key: str) -> FixtureScenario:
    if not SCENARIO_KEY_RE.match(key):
        raise IngestionError("scenario_not_found", "invalid scenario key")
    path = scenarios_root(root) / key / "scenario.json"
    if not path.is_file():
        raise IngestionError("scenario_not_found", f"unknown scenario: {key}")
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    scenario = FixtureScenario.model_validate(data)
    if scenario.key != key:
        raise IngestionError("fixture_invalid", "scenario.json key does not match directory")
    return scenario


def _copy_tree(src: Path, dst: Path, seed: str) -> None:
    if not src.is_dir():
        raise IngestionError("fixture_invalid", f"missing fixture tree: {src.name}/")
    shutil.copytree(src, dst, symlinks=True, dirs_exist_ok=True)
    for file in dst.rglob("*"):
        if file.is_symlink() or not file.is_file() or ".git" in file.parts:
            continue
        if file.stat().st_size > _MAX_SUBSTITUTION_FILE_BYTES:
            continue
        try:
            text = file.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if "__PRS_SYNTHETIC_" in text:
            replaced = _PLACEHOLDER_RE.sub(lambda m: _synthetic_value(m.group(1), seed), text)
            file.write_text(replaced, encoding="utf-8")


def _clear_worktree(staging: Path) -> None:
    for child in staging.iterdir():
        if child.name == ".git":
            continue
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child)
        else:
            child.unlink()


async def materialize_fixture(
    root: Path, scenario: FixtureScenario, dirs: WorkspaceDirs
) -> PRMetadata:
    """Build base/head commits in a staging repo and fetch them into the workspace repo."""
    scenario_dir = scenarios_root(root) / scenario.key
    staging = dirs.root / "staging"
    staging.mkdir(mode=0o700)
    commit_env = {
        "GIT_AUTHOR_NAME": "PR Sentinel Fixtures",
        "GIT_AUTHOR_EMAIL": "fixtures@pr-sentinel.invalid",
        "GIT_COMMITTER_NAME": "PR Sentinel Fixtures",
        "GIT_COMMITTER_EMAIL": "fixtures@pr-sentinel.invalid",
        "GIT_AUTHOR_DATE": _FIXED_DATE,
        "GIT_COMMITTER_DATE": _FIXED_DATE,
    }
    try:
        await run_git(staging, "init", "-q")
        _copy_tree(scenario_dir / "base", staging, scenario.key)
        await run_git(staging, "add", "-A")
        await run_git(staging, "commit", "-q", "--allow-empty", "-m", "Base", env_extra=commit_env)
        await run_git(staging, "branch", "pr-base")
        _clear_worktree(staging)
        _copy_tree(scenario_dir / "head", staging, scenario.key)
        # copytree keeps source mtimes, so a same-size edit can look unchanged to git's stat
        # cache and silently vanish from the diff. Rebuild the index from content instead.
        await run_git(staging, "read-tree", "--empty")
        await run_git(staging, "add", "-A")
        await run_git(
            staging, "commit", "-q", "--allow-empty", "-m", scenario.pr.title, env_extra=commit_env
        )

        await run_git(dirs.repo_dir, "init", "-q")
        await run_git(
            dirs.repo_dir,
            "fetch",
            "-q",
            "--no-tags",
            str(staging),
            f"+refs/heads/main:{HEAD_REF}",
            f"+refs/heads/pr-base:{BASE_REF}",
            allow_local_file_protocol=True,
        )
        head_sha = (await run_git(dirs.repo_dir, "rev-parse", HEAD_REF)).stdout.decode().strip()
        base_sha = (await run_git(dirs.repo_dir, "rev-parse", BASE_REF)).stdout.decode().strip()
    finally:
        shutil.rmtree(staging, ignore_errors=True)

    return PRMetadata(
        owner="fixtures",
        repo=scenario.key,
        number=1,
        url=f"fixture://{scenario.key}",
        title=scenario.pr.title,
        body=scenario.pr.body,
        author=scenario.pr.author,
        state="open",
        base_ref=scenario.pr.base_ref,
        head_ref=scenario.pr.head_ref,
        base_sha=base_sha,
        head_sha=head_sha,
        labels=scenario.pr.labels,
        source="fixture",
    )
