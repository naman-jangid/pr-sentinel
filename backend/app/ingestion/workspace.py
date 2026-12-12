"""Per-analysis workspaces: hardened fetch, checkout, merge-base diff, base-file export."""

from __future__ import annotations

import os
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from app.core.config import Settings
from app.core.pr_url import OWNER_RE, is_valid_repo_name
from app.ingestion.diff import build_diff_summary, parse_name_status_z, parse_numstat_z
from app.ingestion.errors import IngestionError
from app.ingestion.git import run_git
from app.schemas.pr import DiffSummary, PRMetadata, Workspace

HEAD_REF = "refs/prs/head"
BASE_REF = "refs/prs/base"
MAX_BASE_FILE_BYTES = 1024 * 1024
_DIFF_FLAGS = (
    "--no-color",
    "--no-ext-diff",
    "--no-textconv",
    "-M",
    "--src-prefix=a/",
    "--dst-prefix=b/",
)


@dataclass(frozen=True)
class WorkspaceDirs:
    root: Path
    repo_dir: Path
    base_dir: Path
    out_dir: Path


class UnsafePathError(ValueError):
    pass


def safe_join(base: Path, relative: str) -> Path:
    """Join a repository-relative path to `base`, refusing anything that could escape it."""
    if not relative or "\0" in relative:
        raise UnsafePathError("empty or NUL-containing path")
    rel = PurePosixPath(relative)
    if rel.is_absolute() or any(part in ("..", "") for part in rel.parts):
        raise UnsafePathError(f"unsafe path: {relative!r}")
    target = base.joinpath(*rel.parts)
    resolved_base = base.resolve()
    if not target.parent.resolve().is_relative_to(resolved_base):
        raise UnsafePathError(f"path escapes workspace: {relative!r}")
    return target


def create_workspace(settings: Settings, analysis_id: uuid.UUID) -> WorkspaceDirs:
    settings.workspace_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    root = settings.workspace_root / str(analysis_id)
    root.mkdir(mode=0o700)
    dirs = WorkspaceDirs(root, root / "repo", root / "base", root / "out")
    for path in (dirs.repo_dir, dirs.base_dir, dirs.out_dir):
        path.mkdir(mode=0o700)
    return dirs


def remove_workspace(root: Path) -> None:
    shutil.rmtree(root, ignore_errors=True)


async def fetch_github_pr(dirs: WorkspaceDirs, pr: PRMetadata) -> str:
    """Partial-clone fetch of the PR head and base commit. Returns the fetched head SHA."""
    if not OWNER_RE.match(pr.owner) or not is_valid_repo_name(pr.repo):
        raise IngestionError("invalid_repository", "repository name failed validation")
    url = f"https://github.com/{pr.owner}/{pr.repo}.git"  # constructed, never user-supplied
    await run_git(dirs.repo_dir, "init", "-q")
    await run_git(dirs.repo_dir, "remote", "add", "origin", url)
    await run_git(
        dirs.repo_dir,
        "fetch",
        "-q",
        "--filter=blob:none",
        "--no-tags",
        "--no-recurse-submodules",
        "origin",
        f"+refs/pull/{pr.number}/head:{HEAD_REF}",
        f"+{pr.base_sha}:{BASE_REF}",
        timeout_s=180,
    )
    result = await run_git(dirs.repo_dir, "rev-parse", HEAD_REF)
    return result.stdout.decode().strip()


async def finalize_workspace(
    dirs: WorkspaceDirs, settings: Settings
) -> tuple[Workspace, DiffSummary]:
    """Compute merge base and diff, check out head, export base versions of changed files."""
    head_sha = (await run_git(dirs.repo_dir, "rev-parse", HEAD_REF)).stdout.decode().strip()
    base_sha = (await run_git(dirs.repo_dir, "rev-parse", BASE_REF)).stdout.decode().strip()
    mb_result = await run_git(dirs.repo_dir, "merge-base", BASE_REF, HEAD_REF, check=False)
    if mb_result.exit_code != 0:
        raise IngestionError("no_merge_base", "the PR head and base share no common history")
    merge_base = mb_result.stdout.decode().strip()

    name_status = parse_name_status_z(
        (
            await run_git(
                dirs.repo_dir,
                "diff",
                *_DIFF_FLAGS,
                "--name-status",
                "-z",
                merge_base,
                head_sha,
                timeout_s=180,
            )
        ).stdout
    )
    if len(name_status) > settings.max_changed_files:
        raise IngestionError(
            "pr_too_large",
            f"{len(name_status)} changed files exceeds the limit of {settings.max_changed_files}",
        )
    numstat = parse_numstat_z(
        (
            await run_git(
                dirs.repo_dir, "diff", *_DIFF_FLAGS, "--numstat", "-z", merge_base, head_sha
            )
        ).stdout
    )
    patch = await run_git(
        dirs.repo_dir,
        "diff",
        *_DIFF_FLAGS,
        merge_base,
        head_sha,
        max_stdout=settings.max_diff_bytes,
    )
    summary = build_diff_summary(
        name_status,
        numstat,
        patch.stdout.decode("utf-8", errors="replace"),
        patch.stdout_truncated,
    )

    await run_git(dirs.repo_dir, "checkout", "-q", "--detach", "--force", head_sha, timeout_s=180)
    await _export_base_files(dirs, merge_base, summary)

    workspace = Workspace(
        root=dirs.root,
        repo_dir=dirs.repo_dir,
        base_dir=dirs.base_dir,
        out_dir=dirs.out_dir,
        base_sha=base_sha,
        head_sha=head_sha,
        merge_base_sha=merge_base,
    )
    return workspace, summary


async def _export_base_files(dirs: WorkspaceDirs, merge_base: str, summary: DiffSummary) -> None:
    for changed in summary.files:
        if changed.status == "added" or changed.is_binary:
            continue
        base_path = changed.previous_path or changed.path
        try:
            target = safe_join(dirs.base_dir, base_path)
        except UnsafePathError:
            summary.limitations.append(f"Skipped unsafe path in diff: {base_path!r}")
            continue
        result = await run_git(
            dirs.repo_dir,
            "show",
            f"{merge_base}:{base_path}",
            max_stdout=MAX_BASE_FILE_BYTES,
            check=False,
        )
        if result.exit_code != 0 or result.stdout_truncated:
            summary.limitations.append(f"Base version of {base_path} not exported (size/type).")
            continue
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(result.stdout)
