"""Workspace materialisation through real (local) git — no network."""

import json
import os
import uuid
from pathlib import Path

import pytest

from app.ingestion.errors import IngestionError
from app.ingestion.fixture import list_scenarios, load_scenario, materialize_fixture
from app.ingestion.workspace import (
    UnsafePathError,
    create_workspace,
    finalize_workspace,
    remove_workspace,
    safe_join,
)
from tests.conftest import make_settings

REPO_FIXTURES = Path(__file__).resolve().parents[3] / "fixtures" / "scenarios"


@pytest.fixture
def settings(tmp_path: Path):  # type: ignore[no-untyped-def]
    return make_settings(workspace_root=tmp_path / "ws", fixtures_root=REPO_FIXTURES)


async def test_leaked_secret_fixture_materialises(settings) -> None:  # type: ignore[no-untyped-def]
    scenario = load_scenario(settings.fixtures_root, "leaked-secret")
    dirs = create_workspace(settings, uuid.uuid4())
    try:
        meta = await materialize_fixture(settings.fixtures_root, scenario, dirs)
        workspace, diff = await finalize_workspace(dirs, settings)

        assert meta.source == "fixture" and meta.title == "Enable nightly report export to S3"
        assert workspace.merge_base_sha == meta.base_sha
        assert {f.path: f.status for f in diff.files} == {
            "app/settings.py": "modified",
            "app/exporter.py": "modified",
        }
        settings_text = (workspace.repo_dir / "app/settings.py").read_text()
        assert "__PRS_SYNTHETIC_" not in settings_text
        assert 'AWS_ACCESS_KEY_ID = "AKIA' in settings_text
        added = diff.hunks["app/settings.py"][0].added_lines
        key_line = (
            settings_text.splitlines().index(
                next(ln for ln in settings_text.splitlines() if ln.startswith("AWS_ACCESS_KEY_ID"))
            )
            + 1
        )
        assert key_line in added
        assert (workspace.base_dir / "app/settings.py").read_text().count("AWS_ACCESS") == 0
        assert (dirs.repo_dir / ".git").is_dir()
    finally:
        remove_workspace(dirs.root)
    assert not dirs.root.exists()


async def test_fixture_materialisation_is_deterministic(settings) -> None:  # type: ignore[no-untyped-def]
    scenario = load_scenario(settings.fixtures_root, "leaked-secret")
    shas = []
    for _ in range(2):
        dirs = create_workspace(settings, uuid.uuid4())
        try:
            shas.append(
                (await materialize_fixture(settings.fixtures_root, scenario, dirs)).head_sha
            )
        finally:
            remove_workspace(dirs.root)
    assert shas[0] == shas[1]


def _write_fixture(root: Path, key: str, head_files: dict[str, str]) -> None:
    base = root / key / "base"
    head = root / key / "head"
    base.mkdir(parents=True)
    head.mkdir(parents=True)
    (base / "app.py").write_text("x = 1\n")
    (head / "app.py").write_text("x = 2\n")
    for name, content in head_files.items():
        (head / name).write_text(content)
    (root / key / "scenario.json").write_text(
        json.dumps({"key": key, "title": "t", "description": "d", "pr": {"title": "t"}})
    )


async def test_symlinks_are_checked_out_as_plain_files(tmp_path: Path) -> None:
    root = tmp_path / "fx"
    _write_fixture(root, "evil", {})
    (root / "evil" / "head" / "leak").symlink_to("/etc/passwd")
    settings = make_settings(workspace_root=tmp_path / "ws", fixtures_root=root)
    dirs = create_workspace(settings, uuid.uuid4())
    try:
        await materialize_fixture(root, load_scenario(root, "evil"), dirs)
        workspace, _diff = await finalize_workspace(dirs, settings)
        leak = workspace.repo_dir / "leak"
        assert not leak.is_symlink()
        assert leak.read_text() == "/etc/passwd"
    finally:
        remove_workspace(dirs.root)


async def test_repository_hooks_never_run(tmp_path: Path) -> None:
    root = tmp_path / "fx"
    _write_fixture(root, "hooky", {})
    settings = make_settings(workspace_root=tmp_path / "ws", fixtures_root=root)
    dirs = create_workspace(settings, uuid.uuid4())
    marker = tmp_path / "hook-ran"
    try:
        await materialize_fixture(root, load_scenario(root, "hooky"), dirs)
        hook = dirs.repo_dir / ".git" / "hooks" / "post-checkout"
        hook.write_text(f"#!/bin/sh\ntouch {marker}\n")
        hook.chmod(0o755)
        await finalize_workspace(dirs, settings)
        assert not marker.exists()
    finally:
        remove_workspace(dirs.root)


async def test_too_many_changed_files_is_rejected(tmp_path: Path) -> None:
    root = tmp_path / "fx"
    _write_fixture(root, "big", {f"f{i}.py": "y = 1\n" for i in range(5)})
    settings = make_settings(
        workspace_root=tmp_path / "ws", fixtures_root=root, max_changed_files=3
    )
    dirs = create_workspace(settings, uuid.uuid4())
    try:
        await materialize_fixture(root, load_scenario(root, "big"), dirs)
        with pytest.raises(IngestionError) as exc:
            await finalize_workspace(dirs, settings)
        assert exc.value.code == "pr_too_large"
    finally:
        remove_workspace(dirs.root)


def test_safe_join_rejects_escapes(tmp_path: Path) -> None:
    (tmp_path / "inside").mkdir()
    (tmp_path / "inside" / "link").symlink_to(tmp_path.parent)
    assert safe_join(tmp_path, "a/b.py") == tmp_path / "a" / "b.py"
    for bad in ["../x", "/etc/passwd", "a/../../x", "", "a\0b", "inside/link/x"]:
        with pytest.raises(UnsafePathError):
            safe_join(tmp_path, bad)


def test_scenario_keys_are_validated() -> None:
    with pytest.raises(IngestionError):
        load_scenario(REPO_FIXTURES, "../etc")
    assert any(s.key == "leaked-secret" for s in list_scenarios(REPO_FIXTURES))


async def test_same_size_same_mtime_edit_is_in_the_diff(tmp_path: Path) -> None:
    """copytree preserves mtimes: a same-size change must not hide behind git's stat cache."""
    root = tmp_path / "fx"
    _write_fixture(root, "stat", {})
    base, head = root / "stat" / "base" / "app.py", root / "stat" / "head" / "app.py"
    stamp = (1_700_000_000, 1_700_000_000)
    os.utime(base, stamp)
    os.utime(head, stamp)
    settings = make_settings(workspace_root=tmp_path / "ws", fixtures_root=root)
    dirs = create_workspace(settings, uuid.uuid4())
    try:
        await materialize_fixture(root, load_scenario(root, "stat"), dirs)
        _workspace, diff = await finalize_workspace(dirs, settings)
        assert {f.path: f.status for f in diff.files} == {"app.py": "modified"}
    finally:
        remove_workspace(dirs.root)
