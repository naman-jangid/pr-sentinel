"""The only sanctioned way to run external programs (scanners, git).

Guarantees:
- argv list, never a shell;
- scrubbed environment: application secrets are never inherited;
- wall-clock timeout that kills the whole process group;
- CPU-time and file-size rlimits;
- capped stdout/stderr (the remainder is drained and discarded so the child never blocks).
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import shutil
import signal
import sys
import tempfile
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_MAX_STDOUT = 20 * 1024 * 1024
DEFAULT_MAX_STDERR = 64 * 1024
_FSIZE_LIMIT = 512 * 1024 * 1024
_READ_CHUNK = 64 * 1024


@dataclass(frozen=True)
class CommandResult:
    argv: tuple[str, ...]
    exit_code: int | None
    stdout: bytes = b""
    stderr: bytes = b""
    duration_ms: int = 0
    timed_out: bool = False
    stdout_truncated: bool = False
    stderr_truncated: bool = False
    error: str | None = None  # "not_found" | "spawn_failed: ..." — the program did not run
    meta: dict[str, str] = field(default_factory=dict)

    @property
    def ran(self) -> bool:
        return self.error is None


def build_scrubbed_env(home: Path, extra: Mapping[str, str] | None = None) -> dict[str, str]:
    """Minimal environment for child processes. Nothing from the app's env except PATH."""
    env = {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": str(home),
        "TMPDIR": str(home),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "NO_COLOR": "1",
        "TERM": "dumb",
    }
    if extra:
        env.update(extra)
    return env


def _limits_preexec(cpu_seconds: int) -> None:  # pragma: no cover - runs in the child
    import resource

    resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds))
    resource.setrlimit(resource.RLIMIT_FSIZE, (_FSIZE_LIMIT, _FSIZE_LIMIT))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


async def _read_capped(stream: asyncio.StreamReader | None, cap: int) -> tuple[bytes, bool]:
    if stream is None:
        return b"", False
    buf = bytearray()
    truncated = False
    while chunk := await stream.read(_READ_CHUNK):
        room = cap - len(buf)
        if room > 0:
            buf.extend(chunk[:room])
        if len(chunk) > max(room, 0):
            truncated = True
    return bytes(buf), truncated


def _kill_group(proc: asyncio.subprocess.Process) -> None:
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(proc.pid, signal.SIGKILL)


async def run_command(
    argv: Sequence[str],
    *,
    timeout_s: float,
    cwd: Path | None = None,
    env_extra: Mapping[str, str] | None = None,
    home: Path | None = None,
    max_stdout: int = DEFAULT_MAX_STDOUT,
    max_stderr: int = DEFAULT_MAX_STDERR,
) -> CommandResult:
    if not argv or not all(isinstance(a, str) for a in argv):
        raise ValueError("argv must be a non-empty sequence of strings")
    argv_t = tuple(argv)

    tmp_home: str | None = None
    if home is None:
        tmp_home = tempfile.mkdtemp(prefix="prs-home-")
        home = Path(tmp_home)
    try:
        env = build_scrubbed_env(home, env_extra)
        executable = shutil.which(argv_t[0], path=env["PATH"])
        if executable is None:
            return CommandResult(argv=argv_t, exit_code=None, error="not_found")

        cpu_seconds = int(timeout_s * 4) + 10  # multi-threaded tools burn CPU faster than wall time
        preexec = (lambda: _limits_preexec(cpu_seconds)) if sys.platform != "win32" else None
        started = time.monotonic()
        try:
            proc = await asyncio.create_subprocess_exec(
                executable,
                *argv_t[1:],
                cwd=str(cwd) if cwd else None,
                env=env,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                start_new_session=True,
                preexec_fn=preexec,
            )
        except OSError as exc:
            return CommandResult(argv=argv_t, exit_code=None, error=f"spawn_failed: {exc.strerror}")

        readers = asyncio.gather(
            _read_capped(proc.stdout, max_stdout), _read_capped(proc.stderr, max_stderr)
        )
        timed_out = False
        try:
            (stdout, out_trunc), (stderr, err_trunc) = await asyncio.wait_for(
                asyncio.shield(readers), timeout=timeout_s
            )
            await proc.wait()
        except TimeoutError:
            timed_out = True
            _kill_group(proc)
            await proc.wait()
            (stdout, out_trunc), (stderr, err_trunc) = await readers
        finally:
            if proc.returncode is None:
                _kill_group(proc)
                await proc.wait()

        return CommandResult(
            argv=argv_t,
            exit_code=proc.returncode,
            stdout=stdout,
            stderr=stderr,
            duration_ms=int((time.monotonic() - started) * 1000),
            timed_out=timed_out,
            stdout_truncated=out_trunc,
            stderr_truncated=err_trunc,
        )
    finally:
        if tmp_home is not None:
            shutil.rmtree(tmp_home, ignore_errors=True)
