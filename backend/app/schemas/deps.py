"""Dependency intelligence models (SPEC §6.3, risk model §7.3)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Ecosystem = Literal["npm", "pypi"]
ChangeType = Literal["added", "removed", "upgraded", "downgraded", "changed_spec"]
SignalCategory = Literal[
    "install_time_execution",
    "obfuscation",
    "exfiltration",
    "network",
    "process_execution",
    "metadata_anomaly",
]
BEHAVIOURAL_CATEGORIES: frozenset[str] = frozenset(
    {"install_time_execution", "obfuscation", "exfiltration", "network", "process_execution"}
)


class PackageMetadata(BaseModel):
    source: Literal["registry", "fixture"]
    status: Literal["ok", "not_found", "failed"] = "ok"
    first_published_at: datetime | None = None
    version_published_at: datetime | None = None
    latest_version: str | None = None
    maintainer_count: int | None = None
    maintainers_changed: bool | None = None
    has_install_scripts: bool | None = None
    install_scripts: dict[str, str] = Field(default_factory=dict)  # npm scripts, values truncated
    repository_url: str | None = None
    fetched_at: datetime | None = None
    error: str | None = None


class PackageSignal(BaseModel):
    signal_id: str  # e.g. "install_script_network", "guarddog:npm-exfiltrate-sensitive-data"
    category: SignalCategory
    weight: float
    source: Literal["guarddog", "registry_metadata", "sentinel_rules"]
    evidence: str  # human-readable, untrusted text already truncated
    file_path: str | None = None  # inside the package, when known
    simulated: bool = False  # from fixture registry.json / packages/


class DependencyChange(BaseModel):
    ecosystem: Ecosystem
    name: str
    old_version: str | None = None  # resolved (lockfile) or spec (manifest)
    new_version: str | None = None
    change_type: ChangeType
    manifest_path: str | None = None
    lockfile_path: str | None = None
    is_direct: bool = True
    is_dev: bool = False
    importers: list[str] = Field(default_factory=list)
    metadata: PackageMetadata | None = None
    signals: list[PackageSignal] = Field(default_factory=list)
    package_risk: float = 0.0  # risk model §7.3, computed by the risk engine

    @property
    def key(self) -> str:
        return f"{self.ecosystem}:{self.name}"
