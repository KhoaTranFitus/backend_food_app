"""Phase 1 offline acceptance, including negative cases. Run as a module."""
import io
import logging
import os
import sys
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

os.environ["FOODAPP_MODE"] = "demo"
from App import app, create_app  # noqa: E402

MARKER = "SYNTHETIC_CANARY_P1_818"


def check():
    client = app.test_client()
    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").json == {"mode": "demo", "status": "ready"}
    assert client.get("/api/chat/status").json["api_key_configured"] is False
    assert client.post("/api/login", json={}).status_code == 404
    path = "/api/chatbot/favorites-for-route"
    assert client.get(path).status_code == 401
    assert client.get(path, headers={"Authorization": "Bearer " + MARKER}).status_code == 401
    assert client.post("/api/demo/login", json={"account": "unknown"}).status_code == 401
    for account, ids in (("an", [1, 2, 3]), ("binh", [4, 5, 6])):
        login = client.post("/api/demo/login", json={"account": account})
        assert login.status_code == 200 and login.json["user"]["uid"] == account
        headers = {"Authorization": "Bearer " + login.json["token"]}
        assert client.get("/api/profile", headers=headers).json["user"]["uid"] == account
        favorites = client.get(path, headers=headers).json["favorites"]
        assert [item["id"] for item in favorites] == ids
        assert client.post("/api/search", json={"query": "pho"}, headers=headers).json["total"] == 2
        assert client.post("/api/search", json={}, headers=headers).json["total"] == 6
        assert client.post("/api/chat", json={"message": MARKER}, headers=headers).status_code == 200
        route = "/api/chatbot/create-route"
        assert client.post(route, json={"restaurant_ids": ids[:1]}, headers=headers).status_code == 400
        result = client.post(route, json={"restaurant_ids": ids}, headers=headers).json
        assert result["total_stops"] == 3 and len(result["route_coordinates"]) == 5
        assert sorted(stop["id"] for stop in result["route"]) == ids
    with patch("demo.api.load_places", return_value={}):
        broken = create_app("test").test_client()
        assert broken.get("/health/live").status_code == 200
        assert broken.get("/health/ready").status_code == 503
        assert broken.post("/api/demo/login", json={"account": "an"}).status_code == 503
    assert "firebase_admin" not in sys.modules and "routes.chatbot" not in sys.modules


if __name__ == "__main__":
    out = io.StringIO()
    handler = logging.StreamHandler(out)
    logging.getLogger().addHandler(handler)
    with redirect_stdout(out), redirect_stderr(out), patch("socket.socket.connect", side_effect=AssertionError):
        check()
    assert MARKER not in out.getvalue()
    print("PASS offline demo: 200/401/400/404/503, two users, search, chat, routes, no log marker")
