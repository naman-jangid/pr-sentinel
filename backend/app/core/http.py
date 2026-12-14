"""The only sanctioned outbound HTTP client (security model §3).

- HTTPS only, host allowlist, no implicit redirects (each hop is re-validated);
- connect/read timeouts and a response-size cap;
- returns parsed JSON or raises `OutboundRequestError` with a stable code.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx

ALLOWED_HOSTS: frozenset[str] = frozenset(
    {
        "api.github.com",
        "github.com",
        "registry.npmjs.org",
        "pypi.org",
        "api.osv.dev",
        "generativelanguage.googleapis.com",
    }
)
DEFAULT_MAX_BYTES = 5 * 1024 * 1024
MAX_REDIRECTS = 3
USER_AGENT = "pr-sentinel/0.1"


class OutboundRequestError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        status: int | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.status = status
        self.headers: dict[str, str] = dict(headers or {})


def validate_url(url: str, allowed_hosts: frozenset[str] = ALLOWED_HOSTS) -> str:
    parts = urlsplit(url)
    if parts.scheme != "https":
        raise OutboundRequestError("disallowed_scheme", "only https is allowed")
    if parts.username or parts.password:
        raise OutboundRequestError("disallowed_url", "credentials in URL are not allowed")
    if parts.port not in (None, 443):
        raise OutboundRequestError("disallowed_url", "non-standard port")
    host = (parts.hostname or "").lower()
    if host not in allowed_hosts:
        raise OutboundRequestError("disallowed_host", f"host not allowlisted: {host}")
    return url


class SafeHttpClient:
    def __init__(
        self,
        *,
        timeout_s: float = 10.0,
        connect_timeout_s: float = 5.0,
        max_bytes: int = DEFAULT_MAX_BYTES,
        allowed_hosts: frozenset[str] = ALLOWED_HOSTS,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._max_bytes = max_bytes
        self._allowed = allowed_hosts
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_s, connect=connect_timeout_s),
            follow_redirects=False,
            headers={"User-Agent": USER_AGENT},
            transport=transport,
            trust_env=False,  # ignore proxy env vars; outbound policy is explicit
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> SafeHttpClient:
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self.aclose()

    async def get_json(
        self, url: str, headers: Mapping[str, str] | None = None
    ) -> tuple[Any, httpx.Headers]:
        current = validate_url(url, self._allowed)
        for _ in range(MAX_REDIRECTS + 1):
            try:
                async with self._client.stream("GET", current, headers=headers) as response:
                    if response.is_redirect:
                        location = response.headers.get("location", "")
                        current = validate_url(urljoin(current, location), self._allowed)
                        continue
                    body = await self._read_capped(response)
                    if response.status_code >= 400:
                        raise OutboundRequestError(
                            "http_error",
                            f"HTTP {response.status_code}",
                            status=response.status_code,
                            headers=response.headers,
                        )
                    try:
                        return (json.loads(body) if body else None), response.headers
                    except ValueError as exc:
                        raise OutboundRequestError("invalid_json", "response is not JSON") from exc
            except httpx.TimeoutException as exc:
                raise OutboundRequestError("timeout", "request timed out") from exc
            except httpx.TransportError as exc:
                raise OutboundRequestError("network_error", type(exc).__name__) from exc
        raise OutboundRequestError("too_many_redirects", "redirect limit exceeded")

    async def post_json(
        self, url: str, payload: Any, headers: Mapping[str, str] | None = None
    ) -> tuple[Any, httpx.Headers]:
        """POST JSON; redirects are refused (never re-send a body to another location)."""
        current = validate_url(url, self._allowed)
        try:
            async with self._client.stream(
                "POST", current, json=payload, headers=headers
            ) as response:
                if response.is_redirect:
                    raise OutboundRequestError("unexpected_redirect", "POST was redirected")
                body = await self._read_capped(response)
                if response.status_code >= 400:
                    raise OutboundRequestError(
                        "http_error",
                        f"HTTP {response.status_code}",
                        status=response.status_code,
                        headers=response.headers,
                    )
                try:
                    return (json.loads(body) if body else None), response.headers
                except ValueError as exc:
                    raise OutboundRequestError("invalid_json", "response is not JSON") from exc
        except httpx.TimeoutException as exc:
            raise OutboundRequestError("timeout", "request timed out") from exc
        except httpx.TransportError as exc:
            raise OutboundRequestError("network_error", type(exc).__name__) from exc

    async def _read_capped(self, response: httpx.Response) -> bytes:
        declared = response.headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > self._max_bytes:
            raise OutboundRequestError("response_too_large", "declared size exceeds cap")
        buf = bytearray()
        async for chunk in response.aiter_bytes():
            buf.extend(chunk)
            if len(buf) > self._max_bytes:
                raise OutboundRequestError("response_too_large", "response exceeds size cap")
        return bytes(buf)
