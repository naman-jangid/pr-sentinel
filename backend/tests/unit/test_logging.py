import json

import structlog

from app.core.logging import REDACTED, configure_logging, redact, redact_processor, redact_text


def test_sensitive_keys_are_redacted() -> None:
    event = redact_processor(None, "info", {"event": "x", "github_token": "abc", "api_key": "k"})
    assert event["github_token"] == REDACTED
    assert event["api_key"] == REDACTED
    assert event["event"] == "x"


def test_nested_structures_are_redacted() -> None:
    value = redact({"outer": {"password": "p", "list": [{"Authorization": "Bearer abc"}]}})
    assert value == {"outer": {"password": REDACTED, "list": [{"Authorization": REDACTED}]}}


def test_secret_formats_in_free_text_are_redacted() -> None:
    fake_github = "ghp_" + "a" * 36
    fake_google = "AIza" + "b" * 35
    fake_aws = "AKIA" + "C" * 16
    text = f"tokens {fake_github} {fake_google} {fake_aws} and Bearer xyz.abc"
    out = redact_text(text)
    for secret in (fake_github, fake_google, fake_aws, "xyz.abc"):
        assert secret not in out


def test_database_url_password_is_redacted() -> None:
    out = redact_text("connect postgresql+asyncpg://user:hunter2@db:5432/app failed")
    assert "hunter2" not in out
    assert "user:" in out


def test_rendered_json_log_contains_no_secret(capsys) -> None:  # type: ignore[no-untyped-def]
    configure_logging("INFO", "json")
    structlog.get_logger().info("calling", url="https://x:topsecret@api.example/", token="t0k")
    line = capsys.readouterr().out.strip().splitlines()[-1]
    payload = json.loads(line)
    assert "topsecret" not in line and "t0k" not in line
    assert payload["token"] == REDACTED


def test_boolean_flags_under_sensitive_keys_are_kept() -> None:
    event = redact_processor(None, "info", {"event": "x", "integrations": {"github_token": False}})
    assert event["integrations"] == {"github_token": False}
    assert redact_processor(None, "info", {"event": "x", "api_key": None})["api_key"] is None
