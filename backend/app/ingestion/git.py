"""Hardened git invocation (security model §5). All git calls go through `run_git`."""

from __future__ import annotations

from pathlib import Path

from app.ingestion.errors import IngestionError
from app.scanners.runner import CommandResult, run_command

# Config overrides applied to every git command. Repository content can never enable hooks,
# real symlinks, submodules, external diff drivers or non-HTTPS transports.
HARDENING_FLAGS: tuple[str, ...] = (
    "-c",
    "core.hooksPath=/dev/null",
    "-c",
    "core.symlinks=false",
    "-c",
    "core.fsmonitor=false",
    "-c",
    "core.quotePath=false",
    "-c",
    "protocol.allow=never",
    "-c",
    "protocol.https.allow=always",
    "-c",
    "credential.helper=",
    "-c",
    "submodule.recurse=false",
    "-c",
    "diff.external=",
    "-c",
    "advice.detachedHead=false",
    "-c",
    "init.defaultBranch=main",
    "-c",
    "gc.auto=0",
    "-c",
    "maintenance.auto=false",
)

GIT_ENV: dict[str, str] = {
    "GIT_TERMINAL_PROMPT": "0",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_LFS_SKIP_SMUDGE": "1",
    "GIT_ALLOW_PROTOCOL": "https",
}


class GitError(IngestionError):
    pass


async def run_git(
    repo_dir: Path,
    *args: str,
    timeout_s: float = 60.0,
    allow_local_file_protocol: bool = False,
    env_extra: dict[str, str] | None = None,
    max_stdout: int = 20 * 1024 * 1024,
    check: bool = True,
) -> CommandResult:
    """Run `git -C repo_dir <hardening> <args>`.

    `allow_local_file_protocol` is only for fetching from a PR Sentinel-created local staging
    repository (fixtures); it is never used for user-controlled locations.
    """
    flags = list(HARDENING_FLAGS)
    env = dict(GIT_ENV)
    if allow_local_file_protocol:
        flags += ["-c", "protocol.file.allow=always"]
        env["GIT_ALLOW_PROTOCOL"] = "https:file"
    if env_extra:
        env.update(env_extra)
    argv = ["git", "-C", str(repo_dir), *flags, *args]
    result = await run_command(argv, timeout_s=timeout_s, env_extra=env, max_stdout=max_stdout)
    if check:
        if result.error is not None:
            raise GitError("git_unavailable", f"git could not be run ({result.error})")
        if result.timed_out:
            raise GitError("git_timeout", f"git {args[0]} timed out after {timeout_s:.0f}s")
        if result.exit_code != 0:
            stderr = result.stderr.decode("utf-8", errors="replace").strip()[-500:]
            raise GitError("git_failed", f"git {args[0]} failed: {stderr}")
    return result
