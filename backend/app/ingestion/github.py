"""GitHub REST metadata for a public pull request (2 API calls per analysis)."""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any

from app.core.http import OutboundRequestError, SafeHttpClient
from app.core.pr_url import OWNER_RE, is_valid_repo_name
from app.ingestion.errors import IngestionError
from app.schemas.pr import PRMetadata, PRRef

API_BASE = "https://api.github.com"
MAX_BODY_CHARS = 4000


class GitHubClient:
    def __init__(self, http: SafeHttpClient, token: str | None = None) -> None:
        self._http = http
        self._headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if token:
            self._headers["Authorization"] = f"Bearer {token}"

    async def _get(self, path: str, not_found_code: str) -> dict[str, Any]:
        try:
            data, _headers = await self._http.get_json(f"{API_BASE}{path}", headers=self._headers)
        except OutboundRequestError as exc:
            raise _map_error(exc, not_found_code) from exc
        if not isinstance(data, dict):
            raise IngestionError("github_unavailable", "unexpected GitHub API response")
        return data

    async def get_pull_request(self, ref: PRRef, max_repo_size_mb: int) -> PRMetadata:
        pr = await self._get(
            f"/repos/{ref.owner}/{ref.repo}/pulls/{ref.number}", not_found_code="pr_not_found"
        )
        repo = await self._get(f"/repos/{ref.owner}/{ref.repo}", not_found_code="pr_not_found")
        if repo.get("private", True):
            raise IngestionError("repo_not_public", "only public repositories can be analysed")
        size_kb = int(repo.get("size") or 0)
        if size_kb > max_repo_size_mb * 1024:
            raise IngestionError(
                "repo_too_large",
                f"repository is {size_kb // 1024} MB; the limit is {max_repo_size_mb} MB",
            )
        return _to_metadata(ref, pr, size_kb)


def _to_metadata(ref: PRRef, pr: dict[str, Any], size_kb: int) -> PRMetadata:
    base, head = pr.get("base") or {}, pr.get("head") or {}
    base_repo = (base.get("repo") or {}).get("full_name") or ref.full_name
    owner, _, repo_name = base_repo.partition("/")
    if not OWNER_RE.match(owner) or not is_valid_repo_name(repo_name):
        raise IngestionError("github_unavailable", "GitHub returned an invalid repository name")
    head_repo = (head.get("repo") or {}).get("full_name")
    created = pr.get("created_at")
    return PRMetadata(
        owner=owner,
        repo=repo_name,
        number=ref.number,
        url=f"https://github.com/{owner}/{repo_name}/pull/{ref.number}",
        title=str(pr.get("title") or "")[:300],
        body=str(pr.get("body") or "")[:MAX_BODY_CHARS],
        author=(pr.get("user") or {}).get("login"),
        state=str(pr.get("state") or "unknown"),
        merged=bool(pr.get("merged_at")),
        draft=bool(pr.get("draft")),
        base_ref=str(base.get("ref") or ""),
        head_ref=str(head.get("ref") or ""),
        base_sha=str(base.get("sha") or ""),
        head_sha=str(head.get("sha") or ""),
        labels=[str(label.get("name")) for label in pr.get("labels") or [] if label.get("name")],
        created_at=datetime.fromisoformat(created.replace("Z", "+00:00")) if created else None,
        is_fork=head_repo is not None and head_repo != base_repo,
        changed_files_count=pr.get("changed_files"),
        additions=pr.get("additions"),
        deletions=pr.get("deletions"),
        repo_size_kb=size_kb,
        source="github",
    )


def _map_error(exc: OutboundRequestError, not_found_code: str) -> IngestionError:
    headers = {k.lower(): v for k, v in exc.headers.items()}
    if exc.status == 404:
        return IngestionError(not_found_code, "pull request not found or repository is private")
    if exc.status in (403, 429) and (
        headers.get("x-ratelimit-remaining") == "0" or "retry-after" in headers
    ):
        retry_after: int | None = None
        if headers.get("retry-after", "").isdigit():
            retry_after = int(headers["retry-after"])
        elif headers.get("x-ratelimit-reset", "").isdigit():
            retry_after = max(0, int(headers["x-ratelimit-reset"]) - int(time.time()))
        return IngestionError(
            "rate_limited",
            "GitHub API rate limit reached; set GITHUB_TOKEN or retry later",
            retry_after_s=retry_after,
        )
    if exc.status == 401:
        return IngestionError("github_auth_failed", "GitHub rejected the configured GITHUB_TOKEN")
    if exc.code == "timeout":
        return IngestionError("github_timeout", "GitHub API did not respond in time")
    return IngestionError("github_unavailable", f"GitHub API request failed ({exc.code})")
