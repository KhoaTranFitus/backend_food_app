import os
import socket
import sys
from types import ModuleType
from unittest.mock import Mock

import pytest

os.environ["FOODAPP_MODE"] = "test"
os.environ["PYTHON_DOTENV_DISABLED"] = "1"
from App import create_app  # noqa: E402


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def denied(*args, **kwargs):
        pytest.fail("Unexpected real network connection")
    monkeypatch.setattr(socket.socket, "connect", denied)
    monkeypatch.setattr(socket, "create_connection", denied)


@pytest.fixture
def client():
    return create_app("test").test_client()


@pytest.fixture
def login(client):
    def sign_in(uid="an"):
        response = client.post("/api/demo/login", json={"account": uid})
        assert response.status_code == 200
        return {"Authorization": "Bearer " + response.json["token"]}
    return sign_in


@pytest.fixture
def live(monkeypatch):
    # Load the real route handlers, without reading the team's database or credentials.
    import core
    from core import auth_service
    db = ModuleType("core.database")
    for attr in ("DB_RESTAURANTS", "DB_MENUS", "DB_CATEGORIES", "DB_USERS"):
        setattr(db, attr, [])
    db.RESTAURANTS = {}
    db.MENUS_BY_RESTAURANT_ID = {}
    monkeypatch.setitem(sys.modules, "core.database", db)
    monkeypatch.setattr(core, "database", db, raising=False)
    monkeypatch.setattr("dotenv.load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setattr(auth_service, "check_config", lambda: None)
    monkeypatch.setattr(auth_service, "connect", lambda: True)
    monkeypatch.setattr(auth_service.auth, "verify_id_token", Mock(return_value={"uid": "verified"}))
    app = create_app("live")
    from routes.chatbot import agent
    monkeypatch.setattr(agent, "get_user_favorites", lambda uid: [])
    monkeypatch.setattr(agent, "API_KEY", "fictional-provider")
    monkeypatch.setattr(agent, "conversations", {})
    return app.test_client()
