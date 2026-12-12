"""Pull request, diff and workspace models (SPEC §6.3)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

FileStatus = Literal["added", "modified", "removed", "renamed", "copied", "type_changed"]


class PRRef(BaseModel):
    owner: str
    repo: str
    number: int

    @property
    def url(self) -> str:
        return f"https://github.com/{self.owner}/{self.repo}/pull/{self.number}"

    @property
    def full_name(self) -> str:
        return f"{self.owner}/{self.repo}"


class PRMetadata(BaseModel):
    owner: str
    repo: str
    number: int
    url: str
    title: str
    body: str = ""  # truncated
    author: str | None = None
    state: str  # open | closed
    merged: bool = False
    draft: bool = False
    base_ref: str
    head_ref: str
    base_sha: str
    head_sha: str
    labels: list[str] = Field(default_factory=list)
    created_at: datetime | None = None
    is_fork: bool = False
    changed_files_count: int | None = None
    additions: int | None = None
    deletions: int | None = None
    repo_size_kb: int | None = None
    source: Literal["github", "fixture"] = "github"


class Hunk(BaseModel):
    old_start: int
    old_lines: int
    new_start: int
    new_lines: int
    added_lines: list[int] = Field(default_factory=list)  # line numbers in the new file
    removed_lines: list[int] = Field(default_factory=list)  # line numbers in the old file
    header: str = ""


class ChangedFile(BaseModel):
    path: str
    previous_path: str | None = None
    status: FileStatus
    additions: int = 0
    deletions: int = 0
    is_binary: bool = False
    language: str | None = None
    is_test: bool = False
    is_generated: bool = False
    is_manifest: bool = False
    is_lockfile: bool = False
    sensitive_categories: list[str] = Field(default_factory=list)


class DiffSummary(BaseModel):
    files: list[ChangedFile]
    hunks: dict[str, list[Hunk]] = Field(default_factory=dict)
    total_additions: int = 0
    total_deletions: int = 0
    diff_truncated: bool = False
    limitations: list[str] = Field(default_factory=list)


class Workspace(BaseModel):
    """Paths of one analysis workspace. Deleted after the analysis."""

    root: Path
    repo_dir: Path  # git working tree at head
    base_dir: Path  # merge-base versions of changed files
    out_dir: Path  # scanner reports
    base_sha: str
    head_sha: str
    merge_base_sha: str
