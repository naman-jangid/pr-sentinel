from typing import Any

import httpx
import pytest

from app.core.http import SafeHttpClient
from app.ingestion.errors import IngestionError
from app.ingestion.github import GitHubClient
from app.schemas.pr import PRRef

REF = PRRef(owner="octo-org", repo="hello", number=7)

PR_JSON: dict[str, Any] = {
    "title": "Add feature",
    "body": "Body " * 2000,
    "user": {"login": "dev1"},
    "state": "open",
    "merged_at": None,
    "draft": False,
    "base": {"ref": "main", "sha": "a" * 40, "repo": {"full_name": "Octo-Org/Hello"}},
    "head": {"ref": "feat", "sha": "b" * 40, "repo": {"full_name": "someone/Hello"}},
    "labels": [{"name": "security"}],
    "created_at": "2026-12-01T10:00:00Z",
    "changed_files": 3,
    "additions": 10,
    "deletions": 2,
}
REPO_JSON = {"private": False, "size": 2048}


def _client(handler: Any, token: str | None = None) -> GitHubClient:
    return GitHubClient(SafeHttpClient(transport=httpx.MockTransport(handler)), token=token)


async def test_fetches_metadata_with_canonical_names() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=PR_JSON if "/pulls/" in request.url.path else REPO_JSON)

    meta = await _client(handler, token="t0ken").get_pull_request(REF, max_repo_size_mb=300)
    assert (meta.owner, meta.repo, meta.number) == ("Octo-Org", "Hello", 7)
    assert meta.is_fork and meta.base_sha == "a" * 40 and meta.head_sha == "b" * 40
    assert len(meta.body) == 4000
    assert meta.labels == ["security"]
    assert seen[0].headers["Authorization"] == "Bearer t0ken"
    assert all(r.url.host == "api.github.com" for r in seen)


async def test_not_found() -> None:
    with pytest.raises(IngestionError) as exc:
        await _client(lambda r: httpx.Response(404, json={})).get_pull_request(REF, 300)
    assert exc.value.code == "pr_not_found"


async def test_rate_limited_with_reset() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            403, headers={"x-ratelimit-remaining": "0", "retry-after": "60"}, json={}
        )

    with pytest.raises(IngestionError) as exc:
        await _client(handler).get_pull_request(REF, 300)
    assert exc.value.code == "rate_limited" and exc.value.retry_after_s == 60


async def test_private_and_oversized_repos_rejected() -> None:
    def private(request: httpx.Request) -> httpx.Response:
        body = PR_JSON if "/pulls/" in request.url.path else {"private": True, "size": 1}
        return httpx.Response(200, json=body)

    with pytest.raises(IngestionError) as exc:
        await _client(private).get_pull_request(REF, 300)
    assert exc.value.code == "repo_not_public"

    def huge(request: httpx.Request) -> httpx.Response:
        body = PR_JSON if "/pulls/" in request.url.path else {"private": False, "size": 900_000}
        return httpx.Response(200, json=body)

    with pytest.raises(IngestionError) as exc:
        await _client(huge).get_pull_request(REF, 300)
    assert exc.value.code == "repo_too_large"


async def test_malicious_repo_name_from_api_rejected() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "/pulls/" in request.url.path:
            bad = {**PR_JSON, "base": {**PR_JSON["base"], "repo": {"full_name": "a/../../etc"}}}
            return httpx.Response(200, json=bad)
        return httpx.Response(200, json=REPO_JSON)

    with pytest.raises(IngestionError):
        await _client(handler).get_pull_request(REF, 300)
