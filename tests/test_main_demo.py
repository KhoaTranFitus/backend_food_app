"""Original mobile API compatibility without calling any provider."""

import pytest
from demo import api


def test_private_demo_state_and_logout(client, login):
    a = login()
    another = login()
    assert another != a
    url = "/api/favorite/toggle-restaurant"
    added = client.post(url, headers=a, json={"restaurant_id": "4"}).json
    assert added["favorites"] == [1, 2, 3, 4]
    assert client.get("/api/profile", headers=another).json["user"]["favorites"] == [
        1,
        2,
        3,
    ]
    favorites = client.get("/api/chatbot/favorites-for-route", headers=a).json
    assert [p["id"] for p in favorites["favorites"]] == [1, 2, 3, 4]
    assert (
        "Bún Chay Lá"
        in client.post("/api/chat", headers=a, json={"message": "hello"}).json[
            "bot_response"
        ]
    )
    assert client.post(url, headers=a, json={"restaurant_id": 4}).json["favorites"] == [
        1,
        2,
        3,
    ]
    assert client.post("/api/demo/logout", headers=a).status_code == 200
    assert client.get("/api/profile", headers=a).status_code == 401
    assert client.get("/api/profile", headers=another).status_code == 200


def test_orig_screens(client, login):
    a = login("binh")

    def post(path, **data):
        return client.post("/api/" + path, json=data, headers=a)

    assert len(client.get("/api/restaurants", headers=a).json["restaurants"]) == 6
    assert post("search", province="Ha Noi").json["places"] == []
    assert len(post("search", query="pho", province="Ho Chi Minh").json["places"]) == 2
    ids = ["4", "5", "6"]
    items = post("restaurants/details-by-ids", ids=ids).json["restaurants"]
    assert [p["id"] for p in items] == ids and all(p["position"]["lat"] for p in items)
    assert post("restaurants/details-by-ids", ids=["777"]).status_code == 400
    assert client.get("/api/foods/restaurant/1", headers=a).json["menu"][0]["price"] > 0
    assert post("map/address", query="pho").json["results"][0]["poi"]["name"]
    pos = dict(lat=10.774, lon=106.7)
    assert len(post("map/filter", **pos).json["places"]) == 6
    assert len(post("map/filter", **pos, categories=[2]).json["places"]) == 2
    assert post("map/filter", lat=True, lon=90).status_code == 400
    assert post("get-route", end_lat=3).status_code == 400


def test_no_direct_line_on_failure(client, login, monkeypatch):
    header = login()
    payload = dict(start_lat=10.774, start_lon=106.7, end_lat=10.775, end_lon=106.699)
    assert (
        len(
            client.post("/api/get-route", json=payload, headers=header).json[
                "coordinates"
            ]
        )
        == 3
    )
    monkeypatch.setattr(api, "demo_segment", lambda *a: [])
    failed = client.post("/api/get-route", json=payload, headers=header)
    assert failed.status_code == 503 and failed.json["coordinates"] == []


def test_reviews_are_ephemeral(client, login, capsys):
    a, b = login(), login("binh")
    bad = dict(target_id="1", rating=6, comment="test_private_text")
    assert client.post("/api/reviews", json=bad, headers=a).status_code == 400
    row = client.post("/api/reviews", json={**bad, "rating": 5}, headers=a).json[
        "review"
    ]
    path = "/api/reviews/restaurant/1"
    assert client.get(path, headers=a).json["reviews"][0]["id"] == row["id"]
    assert client.get(path, headers=b).json["reviews"] == []
    delete = "/api/reviews/" + row["id"]
    assert client.delete(delete, headers=b).status_code == 404
    assert client.delete(delete, headers=a).status_code == 200
    assert client.get(path, headers=a).json["reviews"] == []
    assert "test_private_text" not in capsys.readouterr().out


@pytest.mark.parametrize(
    "path",
    [
        "/restaurants/details-by-ids",
        "/favorite/toggle-restaurant",
        "/reviews",
        "/get-route",
        "/map/filter",
        "/demo/logout",
    ],
)
def test_private_routes_require_demo_session(client, path):
    assert (
        client.post(
            "/api" + path, headers={"Authorization": "Bearer live-credential"}
        ).status_code
        == 401
    )
