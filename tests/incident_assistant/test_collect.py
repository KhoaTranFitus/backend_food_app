from urllib.parse import parse_qs, urlsplit

import pytest
from tools.incident_assistant.collect import collect
from tools.incident_assistant.validation import Invalid


def response(v=None):
    rows = (
        []
        if v is None
        else [{"metric": {"ignored": "fake-canary"}, "value": [130, str(v)]}]
    )
    return {"status": "success", "data": {"resultType": "vector", "result": rows}}


@pytest.mark.parametrize("job,port", [("foodapp", 19090), ("foodapp36", 19096)])
def test_fixed_queries(job, port):
    def get(target, method, path):
        assert target == port and method == "GET"
        query = parse_qs(urlsplit(path).query)["query"][0]
        assert 'job="' + job + '"' in query
        if "up{" in query:
            return response(125 if "timestamp" in query else 0)
        if 'source="fallback"' in query:
            return response(122 if "timestamp" in query else 1)
        return response()

    packet = collect(job, get, lambda: 130)
    assert [(e["kind"], e["value"], e["age_s"]) for e in packet["evidence"]] == [
        ("up", 0, 5),
        ("fallback", 1, 8),
    ]
    assert "fake-canary" not in repr(packet)


def test_reject_url_and_malformed_response():
    with pytest.raises(Invalid):
        collect("https://example.invalid")
    for data in (response("NaN"), response(140), {}, None):
        with pytest.raises(Invalid):
            collect("foodapp", lambda *_: data, lambda: 130)


def test_live_counts_are_estimates():
    from tools.incident_assistant.render import text, report
    from tools.incident_assistant.rules import diagnose

    def get(port, method, path):
        q = parse_qs(urlsplit(path).query)["query"][0]
        if "foodapp_routes_total" in q and "partial" in q:
            return response(125 if "timestamp" in q else 3.85)
        return response()

    packet = collect("foodapp", get, lambda: 130)
    assert packet["evidence"][0]["value"] == 4
    assert "estimates" in text(packet, report(diagnose(packet), "rules"))
