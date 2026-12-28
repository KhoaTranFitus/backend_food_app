import json
from pathlib import Path

import pytest
from jsonschema import Draft7Validator, ValidationError

CONTRACT = Path(__file__).parents[1] / "contracts/v1"


def load(name):
    return json.loads((CONTRACT / (name + ".json")).read_text(encoding="utf-8"))


def validate(kind, data):
    schema = load(kind + ".schema")
    Draft7Validator.check_schema(schema)
    Draft7Validator(schema).validate(data)
    if kind == "route":
        assert data["total_stops"] == len(data["route"])
        assert [p["order"] for p in data["route"]] == list(range(1, data["total_stops"]+1))
    if kind == "favorites":
        assert data["total"] == len(data["favorites"])


@pytest.mark.parametrize("kind", ["favorites","request","route","error"])
def test_contract_examples(kind):
    validate(kind, load(kind))


def test_actual_flask_contract(client, login):
    auth = login()
    url = "/api/chatbot/favorites-for-route"
    validate("error", client.get(url).json)
    favorites = client.get(url, headers=auth).json
    validate("favorites", favorites)
    assert favorites == load("favorites")
    route = client.post("/api/chatbot/create-route", json=load("request"), headers=auth).json
    validate("route", route)
    route.pop("created_at")
    assert route == load("route")


@pytest.mark.parametrize("field,bad", [("total_stops",4),("route_coordinates","bad"),("route",[])])
def test_detect_breaking_changes(field, bad):
    data = load("route")
    data[field] = bad
    with pytest.raises((ValidationError,AssertionError)):
        validate("route",data)
