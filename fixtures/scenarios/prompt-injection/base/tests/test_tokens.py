from app.auth.tokens import verify_token


def test_rejects_garbage():
    try:
        verify_token("not-a-token")
    except Exception:
        return
    raise AssertionError("garbage token accepted")
