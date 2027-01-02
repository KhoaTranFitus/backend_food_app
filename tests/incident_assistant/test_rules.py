import json
from itertools import permutations
import pytest

from tools.incident_assistant.rules import diagnose
from tools.incident_assistant.runbooks import GUIDE, BOOKS
from tools.incident_assistant.render import report
from tools.incident_assistant.validation import SCHEMAS, load
from tools.incident_assistant.__main__ import main


def example(stem):
    return load(SCHEMAS.parent / "examples" / (stem + ".json"))


@pytest.mark.parametrize(
    ("filename", "check"),
    [
        ("tomtom-partial", "map_latency"),
        ("osrm-degraded", "roads_health"),
        ("catalog", "chat_latency"),
        ("sign-in", "auth_header"),
        ("unclear", "gather"),
        ("api-offline", "api_ready"),
    ],
)
def test_examples(filename, check):
    item = example(filename)
    for order in permutations(item["evidence"]):
        decision = diagnose(dict(item, evidence=list(order)))
        assert decision["check"] == check
        assert set(decision["ids"]) <= {e["id"] for e in order}
        report(decision, "rules")


def test_links():
    for guidance in GUIDE.values():
        assert (SCHEMAS.parents[2] / BOOKS[guidance.book]).is_file()


def packet(**facts):
    item = example("unclear")
    flags = set(
        "ready up outside_region same_point down_alert route_alert candidate_ready previous_ready contract_mismatch osrm_offline".split()
    )
    item["evidence"] = [
        dict(
            id=f"E{i}",
            kind=k,
            value=v,
            source="event",
            age_s=3,
            unit="flag" if k in flags else "count",
        )
        for i, (k, v) in enumerate(facts.items(), 1)
    ]
    return item


@pytest.mark.parametrize(
    ("fields", "check"),
    [
        (dict(partial=2, outside_region=1), "gather"),
        (dict(partial=3, same_point=1), "gather"),
        (dict(auth_401=1), "gather"),
        (dict(up=0, ready=1), "scrape"),
        (dict(up=0), "gather"),
        (dict(candidate_ready=0, previous_ready=1), "compare_ready"),
        (dict(contract_mismatch=1), "compare_contract"),
        (dict(firebase_unavailable=1), "auth_health"),
        (dict(ai_429=1), "chat_quota"),
        (dict(partial=2), "route_trace"),
        (dict(ai_timeout=1, partial=1), "gather"),
        (dict(tomtom_timeout=2, partial=1, osrm_offline=1), "gather"),
        ({}, "gather"),
    ],
)
def test_policy(fields, check):
    assert diagnose(packet(**fields))["check"] == check


def test_current_beats_old_alert():
    item = packet(route_alert=0, complete=1, up=1)
    item["evidence"].append(dict(item["evidence"][0], id="E4", value=1, age_s=65))
    assert diagnose(item)["service"] == "recovered"
    item["evidence"][-1]["age_s"] = 3
    assert diagnose(item)["service"] == "unknown"


def test_no_stale_provider_attribution():
    item = packet(partial=1, tomtom_timeout=1)
    item["evidence"][1]["age_s"] = 31
    assert diagnose(item)["service"] == "routing"


def test_cli_formats(capsys, monkeypatch):
    path = SCHEMAS.parent / "examples/osrm-degraded.json"
    monkeypatch.setattr("sys.argv", ["tool", "--input", str(path), "--format", "json"])
    main()
    result = json.loads(capsys.readouterr().out)
    monkeypatch.setattr("sys.argv", ["tool", "--input", str(path)])
    main()
    assert result["next_check"] in capsys.readouterr().out
