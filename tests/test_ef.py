"""Fixtures never read private project data or use real providers."""

from concurrent.futures import ThreadPoolExecutor
import json
from time import time

import pytest
from flask import Blueprint, Flask, g, jsonify
from core.telemetry import install
from core.itinerary import nearest_stops
from localapp import catalog, directions, trial, suggestions
from localapp.store import Problem


@pytest.fixture
def enabled(tmp_path):
    config = tmp_path / "trial.json"
    db = tmp_path / "limits.db"
    trial.initialize(db)
    config.write_text(
        json.dumps(
            dict(
                free_only_verified=True,
                expires=int(time()) + 600,
                search=5,
                routing=15,
                ai=5,
                tomtom_key="fixture",
                workers_token="fixture",
                account_id="0" * 32,
            )
        )
    )
    return trial.Trial(config, db)


@pytest.fixture
def client(enabled, monkeypatch):
    c = object.__new__(catalog.Catalog)
    c.places = {}
    c.menus = {}
    c.index = {}
    for i, (rid, name, area) in enumerate(
        [
            (
                "store_1",
                "Haidilao Van Hanh Mall",
                "11 Sư Vạn Hạnh, Thành phố Hồ Chí Minh",
            ),
            ("store_2", "Haidilao Crescent Mall", "Quận 7, Hồ Chí Minh"),
            ("store_3", "Jollibee", "Hồ Chí Minh"),
            ("store_4", "Phở Thử", "Hà Nội"),
            ("store_5", "Phở Miền Nam", "Hồ Chí Minh"),
            ("store_6", "Gà", "Đà Nẵng"),
        ]
    ):
        c.places[rid] = dict(
            id=rid,
            name=name,
            address=area,
            lat=10 + i,
            lon=106.1,
            category_id=2,
            price_range="10,000đ-50,000đ",
            open_hours="08–21",
            image_url="",
            rating=4,
        )
        c.index[rid] = (catalog.norm(name), catalog.norm(area), "")
    c.menus["store_3"] = [
        dict(dish_name="Mì Ý Sốt Bò Bằm", price=40000),
        dict(dish_name="Gà sốt", price=None),
    ]
    c.menus["store_1"] = [dict(dish_name="Nước Lẩu Cà Chua (Ngăn)", price=80000)]
    app = Flask(__name__)
    app.config.update(TESTING=True, FOODAPP_MODE="local")
    install(app)
    bp = Blueprint("local", __name__, url_prefix="/api")

    def fake_db(key):
        return {
            "favorites/owner": list(c.places)[:5],
            "favorites/other": ["store_6"],
        }.get(key)

    monkeypatch.setattr(catalog, "database", fake_db)
    monkeypatch.setattr(directions, "database", fake_db)

    @bp.before_request
    def user():
        g.uid = app.config.get("ACTOR", "owner")

    @app.errorhandler(Problem)
    def problem(e):
        return jsonify(error=e.message), e.status

    directions.register_directions(bp, c, enabled)
    monkeypatch.setattr(suggestions, "database", fake_db)
    suggestions.register_chat(bp, c, enabled)
    app.register_blueprint(bp)
    app.config["TRIAL"] = enabled
    app.config["CATALOG"] = c
    return app.test_client()


def test_atomic_quota_survives_restart(enabled, tmp_path):
    def take(i):
        return enabled.available("search", debit=True)

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(take, range(24))) == 5
    restarted = trial.Trial(tmp_path / "trial.json", enabled.ledger)
    assert not restarted.available("search")
    assert not trial.Trial(tmp_path / "trial.json", tmp_path / "missing").available(
        "ai"
    )
    enabled.config["expires"] = 0
    assert not enabled.available("routing")


def test_disabled_has_no_network(tmp_path):
    off = trial.Trial(tmp_path / "absent", tmp_path / "absent")
    assert off.route([(0, 0), (1, 1)], True, 1) == []
    assert off.search("Hanoi") is None
    assert off.rank([], {}) is None


@pytest.mark.parametrize("status", [401, 402, 403, 429])
def test_provider_disables_on_billing_or_quota(enabled, monkeypatch, status):
    calls = []

    def fake(self, *args, **kwargs):
        calls.append(args)
        return type("Response", (), {"status_code": status})()

    monkeypatch.setattr(trial.requests.Session, "request", fake)
    for _ in range(3):
        assert not enabled.route([(0, 1), (2, 3)], True, 1)
    assert len(calls) == 1 and not enabled.available("routing")


def test_search_local_first_and_explicit_external(client, enabled, monkeypatch):
    def post(q, external=False):
        return client.post("/api/map/address", json=dict(query=q, external=external))

    assert post("a" * 151).status_code == 400
    assert post("su van hanh", True).json["results"][0]["id"] == "store_1"
    assert post("not here").json["can_search"]
    sample = {
        "position": {"lat": 10, "lon": 106},
        "poi": {"name": "Place"},
        "extra": "ignore",
    }
    monkeypatch.setattr(
        enabled,
        "send",
        lambda *a, **k: dict(results=[{}, sample, {"position": {"lon": 12}}]),
    )
    result = post("not here", True).json
    assert result["source"] == "tomtom" and len(result["results"]) == 1
    assert "extra" not in result["results"][0]


def test_one_destination(client, enabled, monkeypatch):
    def post(**data):
        return client.post(
            "/api/get-route",
            json=dict(start_lat=10, start_lon=106, end_lat=11, end_lon=107, **data),
        )

    assert not post().json["success"]
    assert client.post("/api/get-route", json={"start_lat": 999}).status_code == 400
    monkeypatch.setattr(enabled, "send", lambda *a, **k: road())
    assert post(external=True).json["total_points"] == 2


def test_routing_uses_remaining_deadline_without_retry(enabled, monkeypatch):
    budgets = []

    def fake(service, method, url, seconds, **kwargs):
        budgets.append(seconds)
        return road()

    monkeypatch.setattr(enabled, "send", fake)
    assert enabled.route([(10, 106), (11, 106)], True, 4.5)
    assert enabled.route([(11, 106), (10, 106)], True, 0.7)
    assert budgets == [4.5, 0.7]


def road():
    return {
        "routes": [
            {
                "legs": [
                    {
                        "points": [
                            {"latitude": 10, "longitude": 106},
                            {"latitude": 11, "longitude": 106},
                        ]
                    }
                ]
            }
        ]
    }


def plan(client, ids=None, **extra):
    return client.post(
        "/api/chatbot/create-route",
        json=dict(restaurant_ids=ids or ["store_1", "store_3", "store_2"], **extra),
        headers={"X-FoodApp-Contract": "2"},
    )


@pytest.mark.parametrize(
    "ids,code",
    [
        (["store_1"], 400),
        (["store_1", "store_1"], 400),
        (["store_1", 3], 400),
        (["store_1", "store_6"], 403),
        ([str(i) for i in range(6)], 400),
    ],
)
def test_route_owner_and_count(client, ids, code):
    assert plan(client, ids).status_code == code


def test_short_budget_no_calls(client, enabled):
    enabled.config["routing"] = 2
    assert enabled.available("routing", 2, debit=True)
    result = plan(client, external=True, user_location=dict(lat=9, lon=106)).json
    assert result["missing_segments"] == result["total_segments"] == 3
    assert result["route_status"] == "unavailable" and result["route_coordinates"] == []
    assert not enabled.available("routing")
    assert plan(client, user_location={"lon": 3}).status_code == 400


def test_legs_and_retry(client, enabled, monkeypatch):
    first = road()["routes"][0]["legs"][0]
    second = {"points": list(reversed(first["points"]))}
    replies = iter(
        [{"routes": [{"legs": [first, {}]}]}, {"routes": [{"legs": [first, second]}]}]
    )
    monkeypatch.setattr(enabled, "send", lambda *a, **k: next(replies))
    r = plan(client, external=True)
    assert r.headers["X-Request-ID"] and r.json["route_status"] == "partial"
    assert r.json["route_coordinates"] == [] and r.json["total_segments"] == 2
    assert [x["id"] for x in r.json["route"]] == ["store_1", "store_2", "store_3"]
    r = plan(client, external=True, preserve_order=True)
    assert r.json["route_status"] == "complete" and r.json["route_coordinates"]
    assert [x["id"] for x in r.json["route"]] == ["store_1", "store_3", "store_2"]


def test_geographic_tsp_fallback_sends_one_continuous_route(
    client, enabled, monkeypatch, capsys
):
    places = client.application.config["CATALOG"].places
    # The open optimum starts west at B, then heads east through A and C.
    for rid, lon in (("store_1", 106.01), ("store_2", 105.989), ("store_3", 106.019)):
        places[rid].update(lat=10.0, lon=lon)
    calls = []

    def fake(service, method, url, seconds, **kwargs):
        assert service == "routing" and method == "GET"
        assert kwargs["params"]["routeType"] == "shortest"
        assert kwargs["params"]["computeBestOrder"] == "false"
        path = [
            tuple(map(float, xy.split(","))) for xy in url.split("/")[-2].split(":")
        ]
        calls.append(path)
        pts = [dict(latitude=x, longitude=y) for x, y in path]
        return {
            "routes": [
                {
                    "legs": [
                        dict(
                            points=pts[i : i + 2], summary=dict(lengthInMeters=1200 + i)
                        )
                        for i in range(3)
                    ]
                }
            ]
        }

    monkeypatch.setattr(enabled, "send", fake)
    enabled.config["routing"] = 1
    reply = plan(
        client,
        ["store_2", "store_3", "store_1"],
        external=True,
        user_location=dict(lat=10.0, lon=106.0),
    ).json
    assert calls == [[(10, 106), (10, 105.989), (10, 106.01), (10, 106.019)]]
    assert reply["has_origin"] and reply["total_segments"] == 3
    assert not enabled.available("routing")
    assert reply["route_status"] == "complete" and len(reply["route_coordinates"]) == 4
    assert [s["id"] for s in reply["route"]] == ["store_2", "store_1", "store_3"]
    assert reply["road_distance_m"] == 3603
    assert [s["road_distance_m"] for s in reply["route"]] == [1200, 1201, 1202]
    output = capsys.readouterr().out
    assert (
        "geographic_tsp" in output
        and "105.989" not in output
        and "store_1" not in output
    )


def test_nearest_geographic_not_flat_degrees():
    east = dict(lat=10.77, lon=106.7101)
    north = dict(lat=10.78, lon=106.7)
    stops = list(nearest_stops([north, east], (10.77, 106.7)))
    assert stops[0][0] is east and 1.09 < stops[0][2] < 1.11


def test_nearest_across_longitude_wrap_and_unrounded_ties():
    a, b = dict(lat=0, lon=179.9), dict(lat=0, lon=-179.98)
    assert next(nearest_stops([a, b], (0, 179.99)))[0] is b
    a, b = dict(lat=0, lon=0.01001), dict(lat=0, lon=0.01)
    assert next(nearest_stops([a, b], (0, 0)))[0] is b
    a["lon"] = -0.01
    assert next(nearest_stops([a, b], (0, 0)))[0] is a


def test_nearest_each_step_for_five_stops_without_gps(client):
    result = plan(client, ["store_4", "store_2", "store_1", "store_5", "store_3"]).json
    assert not result["has_origin"] and result["total_segments"] == 4
    assert result["route"][0]["distance_from_previous"] == 0
    assert [s["id"] for s in result["route"]] == [
        "store_4",
        "store_5",
        "store_3",
        "store_2",
        "store_1",
    ]


@pytest.mark.parametrize("wrong_count", [True, False])
def test_incomplete_or_disconnected_geometry_is_hidden(
    client, enabled, monkeypatch, wrong_count
):
    data = road()
    if not wrong_count:
        data["routes"][0]["legs"] *= 2
    monkeypatch.setattr(enabled, "send", lambda *a, **kw: data)
    result = plan(client, external=True).json
    assert result["missing_segments"] == (2 if wrong_count else 1)
    assert not result["route_coordinates"] and "road_distance_m" not in result


def test_chat_logs_validated_source_only(client, enabled, monkeypatch, capsys):
    replies = iter(
        [[{"ref": "R1", "reason": "rating"}], [{"ref": "bad", "reason": "rating"}]]
    )
    monkeypatch.setattr(enabled, "rank", lambda *a: next(replies))
    for _ in range(2):
        ask(client, "phở", external=True)
    logs = capsys.readouterr().out
    rows = [json.loads(line) for line in logs.splitlines() if line.startswith("{")]
    assert [
        (r["source"], r["outcome"]) for r in rows if r["event"] == "suggestion"
    ] == [("ai", "ai"), ("catalog", "fallback")]
    assert "phở" not in logs and "store_" not in logs


def ask(client, message, prev=None, external=False):
    data = {"message": message, "external": external}
    if prev:
        data.update({k: prev[k] for k in ("conversation_id", "context")})
    reply = client.post("/api/chat", json=data)
    assert reply.status_code == 200
    return reply.json


def ids(reply):
    return [row["item"]["id"] for row in reply["recommendations"]]


@pytest.mark.parametrize(
    "case,query,expect",
    [
        ("EF-01", "Gợi ý quán phở", ["store_4", "store_5"]),
        ("EF-02", "goi y quan pho", ["store_4", "store_5"]),
        ("EF-03", "Phở ở Hà Nội", ["store_4"]),
        ("EF-04", "Quán cơm gần Hcmus", []),
        ("EF-05", "Mì Ý Sốt Bò Bằm dưới 50k", ["store_3"]),
        ("EF-06", "Mì Ý Sốt Bò Bằm tối đa 40k", ["store_3"]),
        ("EF-07", "Mì Ý Sốt Bò Bằm dưới 40k", []),
        ("EF-08", "Mì Ý Sốt Bò Bằm tối đa 40 nghìn", ["store_3"]),
        ("EF-09", "Gà sốt dưới 50k", []),
        ("EF-10", "Nước lẩu cà chua ở Haidilao Van Hanh Mall", ["store_1"]),
        ("EF-11", "Nước lẩu cà chua ở Haidilao Crescent Mall", []),
        ("EF-12", "Haidilao", ["store_1", "store_2"]),
        ("EF-13", "Món không tồn tại xyz", []),
    ],
)
def test_facts(client, case, query, expect):
    reply = ask(client, query)
    assert ids(reply) == expect
    assert reply["source"] == "catalog"
    if case == "EF-04":
        assert "cơ sở" in reply["intro"]
    if case == "EF-10":
        assert "80.000đ" in reply["bot_response"]
    if case in ("EF-05", "EF-06", "EF-08"):
        assert "40.000đ" in reply["bot_response"]


def test_ef14_cheaper(client):
    first = ask(client, "Mì Ý Sốt Bò Bằm dưới 50k")
    again = ask(client, "Rẻ hơn thì sao?", first)
    assert not ids(again) and again["context"]["budget"] == 39999


def test_ef15_favorite_only(client):
    prior = ask(client, "Gợi ý quán phở")
    assert ids(ask(client, "Chỉ quán đã lưu", prior)) == ["store_4", "store_5"]
    client.application.config["ACTOR"] = "other"
    assert not ids(ask(client, "Chỉ quán đã lưu", prior))


@pytest.mark.parametrize("case", ["EF-21", "EF-22", "EF-23", "EF-24"])
def test_untrusted_model(client, enabled, monkeypatch, case):
    def fail(*args):
        if case == "EF-21":
            return [{"ref": "BAD", "reason": "rating"}]
        if case == "EF-22":
            return {"text": "unverified"}
        raise trial.ProviderError("timeout" if case == "EF-23" else "rate_limited")

    monkeypatch.setattr(enabled, "rank", fail)
    reply = ask(client, "phở", external=True)
    assert ids(reply) == ["store_4", "store_5"] and reply["source"] == "catalog"
    assert "AI chưa sẵn sàng" in reply["intro"]


def test_mocked_inference_temporary_references_only(client, enabled, monkeypatch):
    calls = []

    def fake(service, method, url, seconds, **kwargs):
        calls.append(kwargs["json"])
        return {
            "success": True,
            "result": {
                "choices": [
                    {"message": {"content": '[{"ref":"R2","reason":"rating"}]'}}
                ]
            },
        }

    monkeypatch.setattr(enabled, "send", fake)
    assert ids(ask(client, "phở", external=False)) == ["store_4", "store_5"]
    assert not ids(ask(client, "khongtimthay", external=True))
    assert not calls
    answer = ask(client, "phở", external=True)
    assert ids(answer) == ["store_5"] and answer["source"] == "ai"
    assert calls[0]["max_completion_tokens"] == 256
    assert calls[0]["chat_template_kwargs"] == {"enable_thinking": False}
    doc = json.loads(calls[0]["messages"][1]["content"])
    assert list(doc) == ["intent", "options"]
    assert set(doc["options"][0]) == {
        "ref",
        "name",
        "price",
        "dish",
        "reasons",
        "rating",
    }
    assert "store_" not in json.dumps(doc) and "owner" not in json.dumps(doc)


def test_input_validation(client):
    for data in (
        {"message": "x" * 501},
        {"message": {}},
        {"message": "x", "conversation_id": "bad"},
    ):
        assert client.post("/api/chat", json=data).status_code == 400


def test_city_does_not_match_pho_and_branch_lists_all_dishes(client):
    assert ids(ask(client, "Phở ở TP.HCM")) == ["store_5"]
    assert "Gà sốt" in ask(client, "Jollibee có những món gì?")["bot_response"]
    assert ids(ask(client, "Mì Ý dưới 40k")) == []


def test_keep_pho_distinct_from_cheese_and_street():
    for name in ("Phở bò", "Pho Le", "Quán phở gà"):
        assert suggestions.food_match(name, "pho")
    for name in ("Salad Phô Mai Burrata", "Bánh Cá Nhân Phô Mai", "Quán phố cổ"):
        assert not suggestions.food_match(name, "pho")
    assert suggestions.food_match("Bánh phô mai", "pho mai")


@pytest.mark.parametrize("failure", [False, True])
def test_local_roads_never_spend_external_calls(client, enabled, monkeypatch, failure):
    monkeypatch.setenv("FOODAPP_LOCAL_ROADS", "1")
    monkeypatch.setattr(
        enabled, "route", lambda *args: pytest.fail("No external routes")
    )

    def fake(points, preserve):
        assert not preserve
        assert points[0] == (10.71345, 106.72456) and len(points) == 4
        if failure:
            raise trial.ProviderError("timeout")
        path = (0, 2, 1, 3)
        vertices = [dict(latitude=points[i][0], longitude=points[i][1]) for i in path]
        return path, [(vertices[i : i + 2], 1000 + i) for i in range(3)]

    monkeypatch.setattr(directions, "local_plan", fake)
    assert client.get("/api/features").json["local_roads"]
    r = plan(
        client, external=True, user_location=dict(lat=10.71345, lon=106.72456)
    ).json
    assert (
        r["has_origin"]
        and r["total_segments"] == 3
        and enabled.available("routing", 15)
    )
    if failure:
        assert (
            r["ordering"] == "geographic_tsp"
            and not r["route_coordinates"]
            and r["route_source"] == "none"
        )
    else:
        assert [s["id"] for s in r["route"]] == ["store_3", "store_1", "store_2"]
        assert (
            r["road_distance_m"] == 3003
            and r["route_source"] == "osrm"
            and r["ordering"] == "road_tsp"
        )


def test_verified_matrix_two_requests_only_and_no_unapproved_use(
    client, enabled, monkeypatch
):
    monkeypatch.setenv("FOODAPP_LOCAL_ROADS", "1")
    enabled.config["matrix"] = 2
    monkeypatch.setattr(
        directions,
        "local_plan",
        lambda *args: (_ for _ in ()).throw(trial.ProviderError("unavailable")),
    )
    fake_calls = []

    def send(service, method, url, seconds, **kw):
        fake_calls.append(service)
        if service == "matrix":
            assert method == "POST" and kw["json"]["options"]["routeType"] == "fastest"
            points = kw["json"]["origins"]
            assert kw["json"]["destinations"] == points[1:]
            assert len(points) == 4
            costs = [[80, 100, 20], [0, 70, 12], [1, 0, 60], [80, 8, 0]]
            return {
                "data": [
                    dict(
                        originIndex=i,
                        destinationIndex=j,
                        routeSummary=dict(lengthInMeters=costs[i][j]),
                    )
                    for j in reversed(range(3))
                    for i in range(4)
                ]
            }
        assert service == "routing" and kw["params"]["routeType"] == "fastest"
        pts = [
            dict(zip(("latitude", "longitude"), map(float, p.split(","))))
            for p in url.split("/")[-2].split(":")
        ]
        return {"routes": [{"legs": [{"points": pts[i : i + 2]} for i in range(3)]}]}

    monkeypatch.setattr(enabled, "send", send)
    origin = dict(lat=10.001, lon=106.02)
    for choice in [dict(external=True), dict(matrix=True), {}]:
        assert plan(client, user_location=origin, **choice).json["can_request_matrix"]
    assert not fake_calls
    for _ in range(2):
        r = plan(client, user_location=origin, external=True, matrix=True).json
        assert r["ordering"] == "tomtom_tsp" and r["route_status"] == "complete"
        assert [s["id"] for s in r["route"]] == ["store_2", "store_3", "store_1"]
    assert (
        plan(client, user_location=origin, external=True, matrix=True).json[
            "route_status"
        ]
        == "unavailable"
    )
    assert fake_calls == ["matrix", "routing"] * 2


def test_matrix_disabled_by_default_bad_response_and_30_cell_cap(enabled, monkeypatch):
    calls = []
    points = [(9 + i, 106) for i in range(6)]

    def fake(service, method, url, seconds, **kw):
        calls.append(len(kw["json"]["origins"]) * len(kw["json"]["destinations"]))
        return {
            "data": [
                {
                    "originIndex": 1,
                    "destinationIndex": 0,
                    "routeSummary": {"lengthInMeters": 3},
                }
            ]
            * 30
        }

    monkeypatch.setattr(enabled, "send", fake)
    assert enabled.matrix(points, 4) is None
    enabled.config["matrix"] = 2
    assert enabled.matrix(points + [(11, 106)], 4) is None
    assert enabled.matrix(points, 4) is None
    assert calls == [30]



@pytest.mark.parametrize("failure", [None, "outside", "timeout", "empty"])
def test_single_pin_uses_local_road_without_favorites_or_trial(
    client, enabled, monkeypatch, failure
):
    monkeypatch.setenv("FOODAPP_LOCAL_ROADS", "1")
    monkeypatch.setattr(enabled, "route", lambda *a: pytest.fail("Unexpected TomTom"))
    line = [dict(latitude=10.75, longitude=106.6), dict(latitude=10.78, longitude=106.7)]

    def calculate(points, preserve):
        assert points == [(10.75, 106.6), (10.78, 106.7)] and preserve
        if failure in ("outside", "timeout"):
            raise trial.ProviderError(failure)
        return (0, 1), [] if failure else [(line, 1200)]

    monkeypatch.setattr(directions, "local_plan", calculate)
    response = client.post("/api/get-route", json=dict(
        start_lat=10.75, start_lon=106.6, end_lat=10.78, end_lon=106.7, external=False
    ))
    assert response.status_code == 200
    data = response.json
    assert data["success"] == (failure is None)
    assert data["coordinates"] == ([] if failure else line)
    assert data["total_points"] == (0 if failure else 2)
    assert data["route_source"] == ("none" if failure else "osrm")
    assert enabled.available("routing", 15)
