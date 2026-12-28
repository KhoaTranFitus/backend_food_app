"""Local tests use synthetic records and no network or real data files."""

import json
import pytest
from flask import Flask
from localapp import accounts
from localapp.store import Problem
from localapp.catalog import Catalog


@pytest.fixture()
def catalog(tmp_path):
    rows = [
        dict(
            id=k,
            name=name,
            category_id=1,
            lat=lat,
            lon=106.7,
            price_range="10,000đ-30,000đ",
            open_hours="8-18",
            rating=4,
            address=area,
            image_url="",
            tags=[],
        )
        for k, name, area, lat in [
            ("a_1", "Bánh mì Đỏ", "Hồ Chí Minh", 10.77),
            ("b_2", "Bánh mì Đồng", "Hồ Chí Minh", 10.8),
            ("c_3", "Cơm Hà Nội", "Hà Nội", 21.0),
        ]
    ]
    menu = [dict(id=1, restaurant_id="a_1", dish_name="Bún bò Huế", price=20000)]
    for name, data in (("restaurants", rows), ("menus", menu), ("categories", [])):
        (tmp_path / (name + ".json")).write_text(json.dumps(data), encoding="utf8")
    return Catalog(tmp_path)


def test_radius_and_province(catalog):
    origin = dict(lat=10.77, lon=106.7)
    assert catalog.search(origin, {})["total"] == 1
    assert catalog.search(dict(origin, query="banh mi"), {})["total"] == 2
    assert (
        catalog.search(dict(origin, province="Ha Noi"), {})["places"][0]["id"] == "c_3"
    )
    assert catalog.search(dict(query="bun bo hue"), {})["places"][0]["id"] == "a_1"
    assert catalog.search(dict(query="do", limit=1, offset=1), {})["total"] == 2
    assert catalog.search(dict(origin, categories=[]), {}, markers=True)["total"] == 0
    assert catalog.search(dict(origin, max_price=9000), {}, markers=True)["total"] == 0
    assert catalog.rating("a_1", {"a_1": [1, 2]}) == 3.6
    assert catalog.menus.get("b_2", []) == []


@pytest.mark.parametrize(
    "data",
    [
        {"offset": -1},
        {"limit": 1000},
        {"lat": 100, "lon": 0},
        {"categories": [True]},
        {"query": 42},
    ],
)
def test_bad_inputs(catalog, data):
    with pytest.raises(Problem):
        catalog.search(data, {})


def test_codes_limited_and_expire(monkeypatch):
    now = [500]
    monkeypatch.setattr(accounts, "send", lambda *args: None)
    monkeypatch.setattr(accounts, "time", lambda: now[0])
    codes = accounts.Codes()
    codes.issue("a", "u", "reset")
    code = codes.pending["a", "reset"]["code"]
    with pytest.raises(Problem) as limited:
        codes.issue("a", "u", "reset")
    assert limited.value.status == 429
    for _ in range(5):
        with pytest.raises(Problem):
            codes.consume("a", "reset", "wrong")
    with pytest.raises(Problem):
        codes.consume("a", "reset", code)
    now[0] += 35
    codes.issue("a", "u", "reset")
    code = codes.pending["a", "reset"]["code"]
    now[0] += 301
    with pytest.raises(Problem):
        codes.consume("a", "reset", code)


def test_local_rejects_foreign_sessions():
    with Flask(__name__).test_request_context(
        headers={"Authorization": "Bearer demo-test"}
    ):
        with pytest.raises(Problem) as rejected:
            accounts.authenticate()
    assert rejected.value.status == 401


@pytest.mark.parametrize(
    "value", ["data:image/png;base64,YWJj", "https://example.test/p.png", True]
)
def test_invalid_avatar(value):
    with pytest.raises(Problem):
        accounts.avatar(value)
