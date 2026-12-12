import httpx
import pytest

from app.core.http import OutboundRequestError, SafeHttpClient, validate_url


@pytest.mark.parametrize(
    "url",
    [
        "http://api.github.com/x",
        "https://evil.example/x",
        "https://api.github.com.evil.example/x",
        "https://user:pw@api.github.com/x",
        "https://api.github.com:8080/x",
        "file:///etc/passwd",
    ],
)
def test_disallowed_urls(url: str) -> None:
    with pytest.raises(OutboundRequestError):
        validate_url(url)


async def test_returns_json_from_allowed_host() -> None:
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json={"ok": True}))
    async with SafeHttpClient(transport=transport) as client:
        data, _ = await client.get_json("https://api.github.com/repos/a/b")
    assert data == {"ok": True}


async def test_redirect_to_disallowed_host_is_blocked() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "https://169.254.169.254/latest"})

    async with SafeHttpClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(OutboundRequestError) as exc:
            await client.get_json("https://api.github.com/x")
    assert exc.value.code == "disallowed_host"


async def test_redirect_within_allowlist_is_followed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/old":
            return httpx.Response(301, headers={"location": "/new"})
        return httpx.Response(200, json={"path": request.url.path})

    async with SafeHttpClient(transport=httpx.MockTransport(handler)) as client:
        data, _ = await client.get_json("https://api.github.com/old")
    assert data == {"path": "/new"}


async def test_response_size_cap() -> None:
    transport = httpx.MockTransport(lambda req: httpx.Response(200, content=b"x" * 2048))
    async with SafeHttpClient(transport=transport, max_bytes=1024) as client:
        with pytest.raises(OutboundRequestError) as exc:
            await client.get_json("https://api.github.com/big")
    assert exc.value.code == "response_too_large"


async def test_http_error_carries_status_and_headers() -> None:
    transport = httpx.MockTransport(
        lambda req: httpx.Response(403, headers={"x-ratelimit-remaining": "0"}, json={})
    )
    async with SafeHttpClient(transport=transport) as client:
        with pytest.raises(OutboundRequestError) as exc:
            await client.get_json("https://api.github.com/x")
    assert exc.value.status == 403
    assert exc.value.headers["x-ratelimit-remaining"] == "0"
