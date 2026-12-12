"""Package registry metadata (npm, PyPI) through the allowlisted HTTP client, or fixture JSON."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote

from app.core.http import OutboundRequestError, SafeHttpClient
from app.core.logging import get_logger
from app.schemas.deps import DependencyChange, PackageMetadata

log = get_logger(__name__)
REGISTRY_MAX_BYTES = 25 * 1024 * 1024  # full npm packuments of popular packages are large


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _repo_url(value: Any) -> str | None:
    if isinstance(value, dict):
        value = value.get("url")
    return str(value)[:300] if isinstance(value, str) and value.strip() else None


def _maintainer_names(version_doc: Any) -> set[str]:
    people = version_doc.get("maintainers") if isinstance(version_doc, dict) else None
    if not isinstance(people, list):
        return set()
    return {str(p.get("name") if isinstance(p, dict) else p) for p in people}


def parse_npm_packument(doc: Any, version: str | None, old_version: str | None) -> PackageMetadata:
    if not isinstance(doc, dict):
        raise ValueError("npm packument is not an object")
    times = doc.get("time") or {}
    versions = doc.get("versions") or {}
    latest = (doc.get("dist-tags") or {}).get("latest")
    resolved = version if version in versions else latest
    vdoc = versions.get(resolved) or {}
    scripts = vdoc.get("scripts") or {}
    hooks = {
        k: str(v)[:300]
        for k, v in scripts.items()
        if k in ("preinstall", "install", "postinstall", "prepare") and isinstance(v, str)
    }
    old_doc = versions.get(old_version) if old_version else None
    maintainers_changed = (
        _maintainer_names(old_doc) != _maintainer_names(vdoc) if old_doc and vdoc else None
    )
    maintainers = vdoc.get("maintainers") or doc.get("maintainers") or []
    return PackageMetadata(
        source="registry",
        first_published_at=_parse_time(times.get("created")),
        version_published_at=_parse_time(times.get(resolved)) if resolved else None,
        latest_version=str(latest) if latest else None,
        maintainer_count=len(maintainers) if isinstance(maintainers, list) else None,
        maintainers_changed=maintainers_changed,
        has_install_scripts=bool(hooks) or bool(vdoc.get("hasInstallScript")),
        install_scripts=hooks,
        repository_url=_repo_url(vdoc.get("repository") or doc.get("repository")),
        fetched_at=datetime.now(UTC),
    )


def parse_pypi_json(doc: Any, version: str | None) -> PackageMetadata:
    if not isinstance(doc, dict):
        raise ValueError("PyPI response is not an object")
    info = doc.get("info") or {}
    releases = doc.get("releases") or {}
    uploads = [
        t
        for files in releases.values()
        for f in (files or [])
        if (t := _parse_time(f.get("upload_time_iso_8601") or f.get("upload_time")))
    ]
    resolved = version if version in releases else info.get("version")
    version_uploads = [
        t
        for f in releases.get(resolved) or []
        if (t := _parse_time(f.get("upload_time_iso_8601") or f.get("upload_time")))
    ]
    urls = info.get("project_urls") or {}
    repo = next(
        (
            u
            for k, u in urls.items()
            if isinstance(u, str)
            and k.lower() in ("source", "repository", "source code", "code", "github", "homepage")
            and ("github" in u or "gitlab" in u)
        ),
        None,
    )
    return PackageMetadata(
        source="registry",
        first_published_at=min(uploads) if uploads else None,
        version_published_at=min(version_uploads) if version_uploads else None,
        latest_version=info.get("version"),
        maintainer_count=None,  # PyPI's JSON API does not expose maintainers
        has_install_scripts=None,  # sdists may run setup.py; not determinable from metadata
        repository_url=repo,
        fetched_at=datetime.now(UTC),
    )


def _plain_version(spec: str | None) -> str | None:
    if not spec:
        return None
    cleaned = spec.lstrip("^~=<>! ").split(",")[0].strip()
    return cleaned or None


async def fetch_metadata(http: SafeHttpClient, change: DependencyChange) -> PackageMetadata:
    version = _plain_version(change.new_version)
    try:
        if change.ecosystem == "npm":
            doc, _ = await http.get_json(
                f"https://registry.npmjs.org/{quote(change.name, safe='@')}",
                headers={"Accept": "application/json"},
            )
            return parse_npm_packument(doc, version, _plain_version(change.old_version))
        doc, _ = await http.get_json(f"https://pypi.org/pypi/{quote(change.name, safe='')}/json")
        return parse_pypi_json(doc, version)
    except OutboundRequestError as exc:
        status = "not_found" if exc.status == 404 else "failed"
        return PackageMetadata(
            source="registry", status=status, error=str(exc)[:200], fetched_at=datetime.now(UTC)
        )
    except ValueError as exc:
        log.warning("registry_parse_failed", package=change.key, error=type(exc).__name__)
        return PackageMetadata(
            source="registry",
            status="failed",
            error="unparseable response",
            fetched_at=datetime.now(UTC),
        )


def load_fixture_registry(scenario_dir: Path, now: datetime) -> dict[str, PackageMetadata]:
    """Fixture registry.json: {"npm:name": {..., "first_published_days_ago": 3, ...}}.

    Ages are relative so the demo does not drift over time. Values are SIMULATED.
    """
    path = scenario_dir / "registry.json"
    if not path.is_file():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    out: dict[str, PackageMetadata] = {}
    for key, entry in raw.items():
        data = dict(entry)
        if (days := data.pop("first_published_days_ago", None)) is not None:
            data["first_published_at"] = now - timedelta(days=float(days))
        if (hours := data.pop("version_published_hours_ago", None)) is not None:
            data["version_published_at"] = now - timedelta(hours=float(hours))
        data.setdefault("fetched_at", now)
        out[key] = PackageMetadata.model_validate({**data, "source": "fixture"})
    return out
