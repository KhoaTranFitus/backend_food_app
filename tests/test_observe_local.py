"""Private labels, cost controls and degradation accounting for the local API."""
from time import time, monotonic

import pytest
from flask import Flask, g
from prometheus_client import generate_latest

from core.telemetry import install, route_result
from core.providers import ProviderError
from localapp.road_plan import _query
from localapp.trial import Trial, initialize


def local():
    app = Flask(__name__)
    app.config["FOODAPP_MODE"] = "local"
    install(app)
    return app


def test_business_limits_have_no_identifier_labels():
    app = local()

    @app.get("/items/<private>")
    def item(private):
        return "", 401 if private.startswith("a") else 429

    client = app.test_client()
    for name in ("a.secret", "b.secret"):
        client.get("/items/" + name)
    text = generate_latest(app.extensions["telemetry"].registry).decode()
    for status in (401, 429):
        assert f'foodapp_http_rejections_total{{code="{status}"}} 1.0' in text
    assert ".secret" not in text
    assert client.get("/metrics").status_code == 404


def test_ineligible_requests_do_not_page():
    app = local()
    with app.test_request_context():
        metrics = app.extensions["telemetry"]
        for _ in range(4):
            route_result("unavailable", 3)
        assert not metrics.window.active()
        g.road_fault = True
        for _ in range(3):
            route_result("unavailable", 3)
        assert metrics.window.active()


def test_debits_but_not_feature_probes_are_counted(tmp_path):
    app = local()
    ledger = tmp_path / "test.db"
    initialize(ledger)
    trial = Trial(tmp_path / "absent", ledger)
    with app.test_request_context():
        app.preprocess_request()
        assert not trial.available("search", debit=True)
        trial.config = dict(search=1, tomtom_key="fake", expires=time() + 1800)
        assert trial.available("search", debit=True)
        assert not trial.available("search")
        assert not trial.available("search", debit=True)
        trial.block("search")
        assert not trial.available("search", debit=True)
        registry = app.extensions["telemetry"].registry
        for reason in ("disabled", "budget", "provider"):
            assert registry.get_sample_value(
                "foodapp_trial_blocks_total", {"reason": reason, "service": "search"}
            ) == 1


@pytest.mark.parametrize("code,expected", [("NoSegment", "outside"), ("InvalidQuery", "unavailable")])
def test_snap_errors_are_distinct_from_service_failures(code, expected):
    class Mock:
        status_code = 400

        def get(self, *args, **kwargs):
            return self

        def json(self):
            return {"code": code}

    with pytest.raises(ProviderError) as error:
        _query(Mock(), "table", [(1, 1)], monotonic() + 5)
    assert error.value.outcome == expected


def test_grafana_local_panels_use_arrays_and_restrict_job():
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    dashboard = json.loads(
        (root / "ops/local-monitoring/dashboards/local.json").read_text(encoding="utf8")
    )
    assert dashboard["uid"] == "foodapp36"
    assert len(dashboard["panels"]) == 12
    for panel in dashboard["panels"]:
        assert isinstance(panel["fieldConfig"]["overrides"], list)
        assert isinstance(panel["targets"], list) and panel["targets"]
        for target in panel["targets"]:
            assert target["datasource"]["uid"] == "foodapp-prom"
            assert 'job="foodapp36"' in target["expr"]
