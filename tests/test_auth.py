import pytest
from core import auth_service as identity

PATH = "/api/chatbot/favorites-for-route"


@pytest.mark.parametrize("value", [None, "Basic abc", "Bearer", "Bearer demo-sample"])
def test_unauthorized(live, value):
    headers = {"Authorization": value} if value else {}
    assert live.get(PATH, headers=headers).status_code == 401
    identity.auth.verify_id_token.assert_not_called()


@pytest.mark.parametrize("err,expected", [
    (identity.auth.ExpiredIdTokenError("expired", None), 401),
    (identity.auth.InvalidIdTokenError("invalid signature"), 401),
    (identity.auth.InvalidIdTokenError("too early"), 401),
    (ConnectionError(), 503),
])
def test_firebase_unavailable_or_denied(live, err, expected):
    identity.auth.verify_id_token.side_effect = err
    result = live.get(PATH, headers={"Authorization": "Bearer sample"})
    assert result.status_code == expected
    assert result.json["error"]


def test_verified_once(live):
    result = live.get(PATH, headers={"Authorization": "Bearer sample"})
    assert result.status_code == 200 and result.json["user_id"] == "verified"
    identity.auth.verify_id_token.assert_called_once_with("sample", clock_skew_seconds=5)


def test_login_not_shared(live, client):
    assert live.post("/api/demo/login", json={"account": "an"}).status_code == 404
    assert client.post("/api/login", json={}).status_code == 404
    assert client.post("/api/demo/login", json={"account": "other"}).status_code == 401
    assert client.get(PATH).status_code == 401
