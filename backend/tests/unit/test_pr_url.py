import pytest

from app.core.pr_url import InvalidPRURLError, parse_pr_url


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://github.com/octo-org/hello-world/pull/42", ("octo-org", "hello-world", 42)),
        ("  https://github.com/a/b/pull/1/  ", ("a", "b", 1)),
        ("https://github.com/a/b.js/pull/7/files", ("a", "b.js", 7)),
        ("https://github.com/a/my_repo/pull/9999999/commits", ("a", "my_repo", 9999999)),
    ],
)
def test_valid_urls(url: str, expected: tuple[str, str, int]) -> None:
    ref = parse_pr_url(url)
    assert (ref.owner, ref.repo, ref.number) == expected
    assert ref.url == f"https://github.com/{expected[0]}/{expected[1]}/pull/{expected[2]}"


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/a/b/pull/1",  # not https
        "https://github.com.evil.com/a/b/pull/1",  # host suffix
        "https://evil.com/github.com/a/b/pull/1",
        "https://user@github.com/a/b/pull/1",  # credentials
        "https://github.com:8443/a/b/pull/1",  # port
        "https://github.com/a/b/pull/1?x=1",  # query
        "https://github.com/a/b/pull/1#frag",  # fragment
        "https://github.com/a/b/pull/0",  # zero
        "https://github.com/a/b/pull/12345678",  # too long
        "https://github.com/a/b/issues/1",
        "https://github.com/a/../pull/1",
        "https://github.com/a/../../pull/1",
        "https://github.com/a/./pull/1",
        "https://github.com/-a/b/pull/1",  # owner can't start with hyphen
        "https://github.com/a/b/pull/1/files/extra",
        "https://github.com/a/b%2F..%2Fc/pull/1",
        "https://github.com/\uff41/b/pull/1",  # fullwidth unicode "a"
        "https://github.com/a/b.git/pull/1",
        "",
        "github.com/a/b/pull/1",
    ],
)
def test_invalid_urls(url: str) -> None:
    with pytest.raises(InvalidPRURLError):
        parse_pr_url(url)


def test_overlong_input_rejected() -> None:
    with pytest.raises(InvalidPRURLError):
        parse_pr_url("https://github.com/a/b/pull/1" + " " * 400 + "x")
