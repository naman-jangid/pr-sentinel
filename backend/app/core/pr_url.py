"""Strict GitHub pull request URL parsing (security model §3).

The parsed components are the only thing used downstream: outbound URLs are *constructed*
from them against fixed hosts. The user's string itself is never fetched.
"""

from __future__ import annotations

import re

from app.schemas.pr import PRRef

_PR_URL_RE = re.compile(
    r"^https://github\.com/"
    r"(?P<owner>[A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/"
    r"(?P<repo>[A-Za-z0-9._-]{1,100})/"
    r"pull/(?P<number>[1-9][0-9]{0,6})"
    r"(?:/(?:files|commits|checks))?/?$"
)
OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
REPO_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
MAX_URL_LENGTH = 300


class InvalidPRURLError(ValueError):
    """The input is not a canonical public GitHub pull request URL."""


def is_valid_repo_name(name: str) -> bool:
    return bool(REPO_RE.match(name)) and name not in {".", ".."} and not name.endswith(".git")


def parse_pr_url(raw: str) -> PRRef:
    if not isinstance(raw, str):
        raise InvalidPRURLError("URL must be a string")
    value = raw.strip()
    if len(value) > MAX_URL_LENGTH:
        raise InvalidPRURLError("URL is too long")
    match = _PR_URL_RE.match(value)
    if match is None:
        raise InvalidPRURLError("Expected https://github.com/<owner>/<repo>/pull/<number>")
    owner, repo = match.group("owner"), match.group("repo")
    if not is_valid_repo_name(repo):
        raise InvalidPRURLError("Invalid repository name")
    return PRRef(owner=owner, repo=repo, number=int(match.group("number")))
