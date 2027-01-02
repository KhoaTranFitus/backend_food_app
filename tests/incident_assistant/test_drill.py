"""A real Flask request with a local fault. No external service or clock manipulation."""

import json
from pathlib import Path
from unittest.mock import patch

from demo import api
from tools.incident_assistant.rules import diagnose


def test_missing_route_and_recovery(client, login):
    path = Path(__file__).parents[2] / "contracts/v2/request.json"
    request = json.loads(path.read_text(encoding="utf8"))
    headers = {**login(), "X-FoodApp-Contract": "2"}
    metrics = client.application.extensions["telemetry"]

    def call():
        response = client.post(
            "/api/chatbot/create-route", headers=headers, json=request
        )
        assert response.status_code == 200
        assert response.json["total_stops"] == 3
        return response.json

    assert call()["route_status"] == "complete"
    assert not metrics.window.active()
    with patch.object(api, "demo_segment", return_value=[]):
        bad = [call() for _ in range(3)]
        assert all(
            r["missing_segments"] == 2 and not r["route_coordinates"] for r in bad
        )
        count = metrics.registry.get_sample_value(
            "foodapp_route_degradation_threshold_met"
        )
        assert count == 1
        diagnosis = diagnose(
            {
                "case": "T001",
                "profile": "foodapp",
                "release": "test",
                "schema": 1,
                "evidence": [
                    {
                        "id": "E1",
                        "kind": "route_alert",
                        "source": "prometheus",
                        "value": int(count),
                        "unit": "flag",
                        "age_s": 0,
                    },
                    {
                        "id": "E2",
                        "kind": "partial",
                        "source": "event",
                        "value": len(bad),
                        "unit": "count",
                        "age_s": 1,
                    },
                ],
            }
        )
        assert diagnosis["check"] == "route_trace"
    assert call()["route_status"] == "complete"
    # A new good response alone need not clear a rolling alert.
    assert metrics.window.active()
