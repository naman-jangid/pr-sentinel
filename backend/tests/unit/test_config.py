import pytest
from pydantic import ValidationError

from tests.conftest import make_settings


def test_empty_optional_secrets_are_not_configured() -> None:
    settings = make_settings(gemini_api_key="", gemini_model="  ", github_token="")
    assert settings.gemini_api_key is None
    assert settings.github_token is None
    assert settings.integrations_summary() == {"gemini": False, "github_token": False}


def test_gemini_requires_key_and_model() -> None:
    assert not make_settings(gemini_api_key="k").gemini_configured
    assert make_settings(gemini_api_key="k", gemini_model="m").gemini_configured


def test_production_requires_ip_hash_salt() -> None:
    with pytest.raises(ValidationError, match="IP_HASH_SALT"):
        make_settings(app_env="production")
    assert make_settings(app_env="production", ip_hash_salt="random-value").app_env == "production"


@pytest.mark.parametrize(
    ("env", "override", "expected"),
    [("local", None, True), ("production", None, False), ("production", True, True)],
)
def test_analysis_listing_default_depends_on_env(
    env: str, override: bool | None, expected: bool
) -> None:
    settings = make_settings(app_env=env, ip_hash_salt="s", enable_analysis_listing=override)
    assert settings.analysis_listing_enabled is expected


def test_secrets_are_not_exposed_in_repr() -> None:
    settings = make_settings(gemini_api_key="super-secret-value")
    assert "super-secret-value" not in repr(settings)


def test_inline_comment_values_are_unset() -> None:
    # Docker Compose turns "GEMINI_MODEL=   # note" into the value "# note".
    settings = make_settings(gemini_api_key="k", gemini_model="# e.g. a model id")
    assert settings.gemini_model is None and not settings.gemini_configured
