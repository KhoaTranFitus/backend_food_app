from unittest.mock import Mock
import pytest
import requests


@pytest.mark.parametrize("kind,expected", [
    ("ok", 200), ("timeout", 504), ("json", 500), ("missing", 500), ("provider", 500)
])
def test_provider(live, monkeypatch, kind, expected, caplog, capsys):
    reply = Mock(status_code=502 if kind == "provider" else 200)
    reply.json.return_value = {} if kind == "missing" else {"choices":[{"message":{"content":"sample-response"}}]}
    if kind == "json":
        reply.json.side_effect = ValueError("private-marker")
    post = Mock(return_value=reply)
    if kind == "timeout":
        post.side_effect = requests.Timeout("private-marker")
    monkeypatch.setattr(requests, "post", post)
    result = live.post("/api/chat", json={"message":"private-marker"})
    post.assert_called_once()
    assert result.status_code == expected
    if expected == 200:
        assert result.json["bot_response"] == "sample-response"
    else:
        assert result.json["error"] and "private-marker" not in result.text
    assert live.get("/api/chat/status").status_code == 200
    assert live.get("/health/live").status_code == 200
    logs = caplog.text + "".join(capsys.readouterr())
    assert "private-marker" not in logs and "sample-response" not in logs


def test_demo_suggestion_and_search(client, login):
    auth = login()
    assert client.post("/api/chat", json={}, headers=auth).status_code == 400
    res = client.post("/api/chat", json={"message":"demo"}, headers=auth)
    assert "Phở Mây" in res.json["bot_response"]
    assert client.post("/api/search", json={"query":"pho"}, headers=auth).json["total"] == 2
