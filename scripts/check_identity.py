"""Exercise the live token boundary against the SDK interface, without any keys."""
import os
from unittest.mock import patch

os.environ["FOODAPP_MODE"] = "test"
from App import app  # noqa: E402
from core import auth_service as identity  # noqa: E402


def verify(header, *, failure=None):
    headers = {"Authorization": header} if header else {}
    with app.test_request_context(headers=headers), patch.object(
        identity.auth, "verify_id_token", return_value={"uid": "verified"}, side_effect=failure
    ) as sdk:
        try:
            value = identity.get_uid_from_auth_header()
        except ValueError:
            return "denied"
        except identity.AuthUnavailable:
            return "unavailable"
        sdk.assert_called_once_with("sample", clock_skew_seconds=5)
        return value


if __name__ == "__main__":
    token = "Bearer sample"
    assert verify(token) == "verified"
    assert verify(None) == "denied"
    assert verify("Basic sample") == "denied"
    assert verify("Bearer demo-sample") == "denied"
    assert verify(token, failure=identity.auth.ExpiredIdTokenError("expired", None)) == "denied"
    for reason in ("invalid signature", "Token used too early"):
        assert verify(token, failure=identity.auth.InvalidIdTokenError(reason)) == "denied"
    assert verify(token, failure=ConnectionError()) == "unavailable"
    print("PASS live identity boundary with mocked Firebase SDK, including skew and outage")
