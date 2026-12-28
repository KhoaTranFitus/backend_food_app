from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time
from unittest.mock import Mock

from jsonschema import Draft7Validator
from prometheus_client import generate_latest
import pytest
import requests

from core.telemetry import Window
from core.providers import attempt, ProviderError
from core.itinerary import itinerary_response
from demo import api
from services import tomtom_service as tom

BASE = Path(__file__).parents[1]
V2 = BASE / "contracts/v2"
PATH = "/api/chatbot/create-route"


def read(name):
    return json.loads((V2 / (name + ".json")).read_text(encoding="utf-8"))


def auth(login):
    return {**login(), "X-FoodApp-Contract": "2"}


@pytest.mark.parametrize("kind", ["request", "error", "favorites"])
def test_examples(kind):
    Draft7Validator(read(kind + ".schema")).validate(read(kind))


@pytest.mark.parametrize(
    "missing,name", [(0, "route"), (1, "partial"), (2, "unavailable")]
)
def test_examples_match_real_backend(missing, name, client, login, monkeypatch):
    real = api.demo_segment
    monkeypatch.setattr(
        api,
        "demo_segment",
        lambda *args: []
        if missing == 2 or (missing and args[2] == 10.779)
        else real(*args),
    )
    data = client.post(PATH, headers=auth(login), json=read("request")).json
    data.pop("created_at")
    assert data == read(name)
    schema = read("route.schema")
    Draft7Validator.check_schema(schema)
    Draft7Validator(schema).validate(data)
    result = client.post(PATH, headers=login(), json=read("request"))
    assert result.status_code == (503 if missing else 200)
    if missing:
        assert "route_coordinates" not in result.json


@pytest.mark.parametrize(
    "bad",
    [
        None,
        [],
        [{}],
        [{}, {}],
        [{"latitude": True, "longitude": 0}] * 2,
        [{"latitude": 0, "longitude": 181}] * 2,
        [{"latitude": float("nan"), "longitude": 0}] * 2,
    ],
)
def test_invalid_geometry_never_drawn(client, login, monkeypatch, bad):
    monkeypatch.setattr(api, "demo_segment", lambda *args: bad)
    result = client.post(PATH, headers=auth(login), json=read("request")).json
    assert result["route_coordinates"] == [] and result["missing_segments"] == 2


def test_origin_and_deadline(client, monkeypatch):
    places = api.load_places(BASE / "demo/places.json")
    with client.application.test_request_context(headers={"X-FoodApp-Contract": "2"}):
        times = iter([0, 1, 5, 6, 7])
        monkeypatch.setattr("core.itinerary.monotonic", lambda: next(times, 8))
        segment = Mock(side_effect=api.demo_segment)
        data = itinerary_response(
            "fixture",
            dict(read("request"), user_location={"lat": 0, "lon": 0}),
            places,
            segment,
        ).json
        assert (
            segment.call_count == 1
            and data["total_segments"] == data["missing_segments"] == 3
        )
        assert data["has_origin"] and data["route_coordinates"] == []


def test_window():
    t = [0]
    window = Window(lambda: t[0])
    for _ in range(2):
        window.record()
        assert not window.active()
    window.record()
    t[0] = 29.99
    assert window.active()
    t[0] = 30
    assert not window.active()
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda _: window.record(), range(100)))
    assert len(window.times) == 3 and window.active() and not Window().active()


@pytest.mark.parametrize("code,attempts", [(502, 3), (503, 3), (429, 2), (400, 2)])
def test_single_retry_limit_and_metrics(monkeypatch, client, login, code, attempts):
    get = Mock(return_value=Mock(status_code=code))
    monkeypatch.setattr(tom, "TOMTOM_API_KEY", "synthetic")
    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr(api, "demo_segment", tom.get_route_coordinates)
    result = client.post(PATH, headers=auth(login), json=read("request"))
    assert get.call_count == attempts and result.json["route_status"] == "unavailable"
    registry = client.application.extensions["telemetry"].registry
    assert (
        registry.get_sample_value("foodapp_routes_total", {"status": "unavailable"})
        == 1
    )
    assert (
        registry.get_sample_value(
            "foodapp_dependency_duration_seconds_count", {"provider": "tomtom"}
        )
        == attempts
    )


def test_wall_timeout():
    with pytest.raises(ProviderError, match="timeout"):
        attempt("ai", lambda: time.sleep(0.08), 0.01)


def test_identity_in_isolated_request_context():
    from scripts.check_identity import verify

    assert verify("Bearer sample") == "verified"


def test_privacy_and_headers(client, login, capsys):
    marker = "private_probe_7"
    for path in (
        "/health/live",
        "/health/ready",
        "/metrics",
        "/api/profile",
        "/" + marker,
    ):
        res = client.get(
            path + "?q=" + marker,
            headers={"X-Request-ID": marker, "Authorization": marker},
        )
        assert len(res.headers["X-Request-ID"]) == 32
        if path == "/metrics":
            assert res.status_code == 404
    res = client.post("/api/chat", headers=login(), json={"message": marker})
    metrics = generate_latest(
        client.application.extensions["telemetry"].registry
    ).decode()
    logs = capsys.readouterr().out
    assert (
        res.headers["X-Request-ID"] in logs
        and res.headers["X-Request-ID"] not in metrics
    )
    assert (
        marker not in logs + metrics
        and "readiness" not in metrics
        and "demo-" not in logs
    )


@pytest.mark.parametrize("upstream,expected", [(429, 429), (504, 504)])
def test_no_post_retry(live, monkeypatch, upstream, expected):
    post = Mock(return_value=Mock(status_code=upstream))
    monkeypatch.setattr(requests, "post", post)
    response = live.post("/api/chat", json={"message": "x"})
    assert (
        response.status_code == expected and len(response.headers["X-Request-ID"]) == 32
    )
    post.assert_called_once()
    assert post.call_args.kwargs["allow_redirects"] is False
