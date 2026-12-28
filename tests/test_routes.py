import pytest

from core.itinerary import itinerary_response
from demo.api import demo_segment, load_places
from pathlib import Path

PATH = "/api/chatbot/create-route"


@pytest.mark.parametrize("user,ids", [("an", [1, 2, 3]), ("binh", [4, 5, 6])])
def test_private_lists_and_routes(client, login, user, ids):
    auth = login(user)
    fav = client.get("/api/chatbot/favorites-for-route", headers=auth).json
    assert fav["user_id"] == user and [r["id"] for r in fav["favorites"]] == ids
    data = {"restaurant_ids": ids, "user_location": {"lat":0, "lon":0}}
    result = client.post(PATH, headers=auth, json=data)
    assert result.status_code == 200
    plan = result.json
    assert plan["total_stops"] == 3 and plan["user_id"] == user
    assert [stop["id"] for stop in plan["route"]] == ids
    assert plan["route"][0]["distance_from_previous"] == 0
    assert len(plan["route_coordinates"]) == 5


@pytest.mark.parametrize("ids,code", [([],400), ([1],400), ("1,2",400), ([1,99],404)])
def test_bad_selection(client, login, ids, code):
    res = client.post(PATH, headers=login(), json={"restaurant_ids":ids})
    assert res.status_code == code and res.json["error"]


@pytest.mark.parametrize("with_start,first", [(True,3),(False,1)])
def test_shared_planner_respects_start(client, with_start, first):
    places = load_places(Path(__file__).parents[1] / "demo/places.json")
    payload = {"restaurant_ids":[1,2,3]}
    if with_start:
        payload["user_location"] = places["3"]
    with client.application.app_context():
        result = itinerary_response("fixture",payload,places,demo_segment).json
        assert result["route"][0]["id"] == first
        assert sorted(s["id"] for s in result["route"]) == [1,2,3]


def test_regression_search_checks_identity_not_just_count(client, login):
    result = client.post("/api/search", json={"query":"pho"}, headers=login()).json
    assert sorted((r["id"],r["name"]) for r in result["places"]) == [
        (1,"Phở Mây"), (5,"Phở Gừng")
    ]
