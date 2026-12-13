"""GuardDog adapter: static analysis of added/changed packages (never installed or executed)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from app.scanners.runner import run_command
from app.scanners.versions import TOOL_ENV
from app.schemas.deps import DependencyChange

TIMEOUT_S = 120.0
MAX_PACKAGES = 8
_MAX_REPORT_BYTES = 10 * 1024 * 1024


class GuardDogError(Exception):
    pass


def build_command(ecosystem: str, target: str, version: str | None) -> list[str]:
    argv = [
        "guarddog",
        "pypi" if ecosystem == "pypi" else "npm",
        "scan",
        target,
        "--output-format",
        "json",
    ]
    if version:
        argv += ["--version", version]
    return argv


def copy_local_package(src: Path, dst: Path) -> Path:
    """Copy a fixture package into the workspace (GuardDog's sandbox cannot read some bind
    mounts). Symlinks are not followed or copied."""
    if dst.exists():
        shutil.rmtree(dst)

    def ignore(directory: str, names: list[str]) -> list[str]:
        return [n for n in names if (Path(directory) / n).is_symlink()]

    shutil.copytree(src, dst, symlinks=True, ignore=ignore)
    return dst


def parse_output(stdout: bytes) -> dict[str, Any]:
    text = stdout.decode("utf-8", errors="replace").strip()
    start = text.find("{")
    if start < 0:
        raise ValueError("no JSON object in GuardDog output")
    data = json.loads(text[start:])
    if not isinstance(data, dict) or not isinstance(data.get("results"), dict):
        raise ValueError("unexpected GuardDog output shape")
    return data


async def scan_package(
    change: DependencyChange, out_dir: Path, local_dir: Path | None
) -> dict[str, Any]:
    """Returns GuardDog's `results` mapping (rule id -> matches). Raises GuardDogError."""
    if local_dir is not None:
        target = str(
            copy_local_package(local_dir, out_dir / "guarddog" / change.name.replace("/", "__"))
        )
        version = None
    else:
        target = change.name
        version = (change.new_version or "").lstrip("^~=<>! ") or None
    work = out_dir / "guarddog-home"
    work.mkdir(parents=True, exist_ok=True)
    result = await run_command(
        build_command(change.ecosystem, target, version),
        timeout_s=TIMEOUT_S,
        cwd=work,
        home=work,
        env_extra=TOOL_ENV,
        max_stdout=_MAX_REPORT_BYTES,
    )
    if result.error == "not_found":
        raise GuardDogError("GuardDog is not installed in this environment")
    if result.timed_out:
        raise GuardDogError(f"GuardDog exceeded {TIMEOUT_S:.0f}s")
    if result.exit_code != 0:
        raise GuardDogError(f"GuardDog exited with code {result.exit_code}")
    try:
        data = parse_output(result.stdout)
    except ValueError as exc:
        raise GuardDogError(f"GuardDog output could not be parsed ({exc})") from exc
    errors = data.get("errors") or {}
    if errors and not any(data["results"].values()):
        first = next(iter(errors.values()))
        raise GuardDogError(f"GuardDog reported errors: {str(first)[:200]}")
    results: dict[str, Any] = data["results"]
    return results
