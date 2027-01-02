"""Read a fixed set of local Prometheus series or validate a bounded replay."""

import argparse
import http.client
import json
import math
import time
from urllib.parse import urlencode

from .validation import Invalid, decode, load, validate

PORTS = {"foodapp": 19090, "foodapp36": 19096}
GAUGES = {
    "up": "up",
    "route_alert": "foodapp_route_degradation_threshold_met",
    "down_alert": 'ALERTS{alertname="FoodAppTargetDown",alertstate="firing"}',
}
COUNTERS = {
    "partial": 'foodapp_routes_total{status=~"partial|unavailable"}',
    "complete": 'foodapp_routes_total{status="complete"}',
    "tomtom_timeout": 'foodapp_dependency_requests_total{provider="tomtom",outcome="timeout"}',
    "ai_timeout": 'foodapp_dependency_requests_total{provider="ai",outcome="timeout"}',
    "ai_429": 'foodapp_dependency_requests_total{provider="ai",outcome="rate_limited"}',
    "auth_401": 'foodapp_http_rejections_total{code="401"}',
    "http_5xx": 'foodapp_http_requests_total{status_class="5xx"}',
    "fallback": 'foodapp_suggestions_total{source="fallback"}',
}


def request_json(port, method, path, body=None, timeout=2, limit=65536):
    # A direct connection ignores proxy variables and never follows redirects.
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        conn.request(
            method, path, body=body, headers={"Content-Type": "application/json"}
        )
        response = conn.getresponse()
        if response.status != 200:
            raise OSError("local service unavailable")
        return decode(response.read(limit + 1), limit)
    finally:
        conn.close()


def _scalar(response):
    if not isinstance(response, dict) or response.get("status") != "success":
        raise Invalid()
    data = response.get("data")
    if not isinstance(data, dict) or data.get("resultType") != "vector":
        raise Invalid()
    results = data.get("result")
    if not isinstance(results, list) or len(results) > 1:
        raise Invalid()
    if not results:
        return None
    try:
        stamp, text = results[0]["value"]
        val = float(text)
        if not math.isfinite(val) or val < 0 or not math.isfinite(stamp):
            raise Invalid()
        return val
    except (TypeError, ValueError, OverflowError, KeyError):
        raise Invalid() from None


def _selector(metric, job):
    prefix = metric[:-1] + "," if metric.endswith("}") else metric + "{"
    return prefix + 'job="' + job + '"}'


def collect(profile, fetch=request_json, clock=time.time):
    if profile not in PORTS:
        raise Invalid()
    now = int(clock())

    def query(expr):
        path = "/api/v1/query?" + urlencode({"query": expr, "time": now})
        return _scalar(fetch(PORTS[profile], "GET", path))

    evidence = []
    for kind, metric in {**GAUGES, **COUNTERS}.items():
        selector = _selector(metric, profile)
        # Query the original sample timestamp, not the instant-query timestamp.
        latest = query("min(timestamp(" + selector + "))")
        if latest is None:
            continue
        if latest > now or latest < now - 86400:
            raise Invalid()
        value = query(
            selector if kind in GAUGES else "sum(increase(" + selector + "[30s]))"
        )
        if value is None:
            continue
        flag = kind in GAUGES or kind == "fallback"
        if kind in GAUGES and value not in (0, 1):
            raise Invalid()
        evidence.append(
            {
                "id": f"E{len(evidence) + 1}",
                "kind": kind,
                "value": int(value > 0) if flag else round(value),
                "unit": "flag" if flag else "count",
                "source": "prometheus",
                "age_s": math.ceil(now - latest),
            }
        )
    return validate(
        {
            "schema": 1,
            "case": "L000",
            "profile": profile,
            "release": "unknown",
            "evidence": evidence,
        }
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--profile", choices=list(PORTS))
    source.add_argument("--input")
    args = parser.parse_args()
    try:
        packet = load(args.input) if args.input else collect(args.profile)
    except (ValueError, OSError, http.client.HTTPException):
        parser.exit(2, "collection failed: invalid input or local target unavailable\n")
    print(json.dumps(packet, indent=2))


if __name__ == "__main__":
    main()
