from app.uploader import build_client_config


def test_config_has_keys() -> None:
    cfg = build_client_config("id", "secret")
    assert set(cfg) == {"access_key_id", "secret_access_key"}
