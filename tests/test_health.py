import pytest
from App import create_app
from demo.api import load_places


def test_ready(client):
    assert client.get("/health/ready").json == {"status": "ready", "mode": "test"}
    assert client.get("/health/live").status_code == 200
    assert client.get("/api/chat/status").json["api_key_configured"] is False


@pytest.mark.parametrize("content", [None, "broken", "[]", "[null]"])
def test_missing_fixture(monkeypatch, tmp_path, content):
    path = tmp_path / "broken.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    monkeypatch.setattr("demo.api.load_places", lambda _: load_places(path))
    client = create_app("test").test_client()
    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").status_code == 503
    assert client.post("/api/demo/login", json={"account":"an"}).status_code == 503


def test_live_outage(live, monkeypatch):
    monkeypatch.setattr("core.auth_service.connect", lambda: False)
    assert live.get("/health/ready").status_code == 503
    assert live.get("/health/live").status_code == 200
    assert live.get("/api/chatbot/favorites-for-route").status_code == 503
