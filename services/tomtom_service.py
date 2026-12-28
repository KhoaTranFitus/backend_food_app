"""Routing credentials stay on the server."""

import os

import requests
from time import monotonic
from flask import g, has_request_context
from core.itinerary import valid_segment
from core.providers import attempt, ProviderError

TOMTOM_API_KEY = os.getenv("TOMTOM_API_KEY")


def get_route_coordinates(start_lat, start_lon, end_lat, end_lon):
    if not TOMTOM_API_KEY:
        return []
    path = f"{start_lat},{start_lon}:{end_lat},{end_lon}"
    state = g if has_request_context() else {}
    deadline = state.get("route_deadline", monotonic() + 4.5)

    def fetch():
        response = requests.get(
            f"https://api.tomtom.com/routing/1/calculateRoute/{path}/json",
            params={"key": TOMTOM_API_KEY, "routeType": "fastest", "traffic": "false"},
            timeout=(min(0.5, limit), min(2.1, limit)),
            allow_redirects=False,
        )
        if response.status_code != 200:
            if response.status_code in (502, 503):
                raise ProviderError("transient")
            raise ProviderError(
                "rate_limited" if response.status_code == 429 else "upstream"
            )
        routes = response.json().get("routes") or []
        if not routes:
            raise ProviderError("empty")
        points = [p for leg in routes[0]["legs"] for p in leg["points"]]
        if not valid_segment(points):
            raise ProviderError("invalid")
        return [dict(latitude=p["latitude"], longitude=p["longitude"]) for p in points]

    for _ in range(2):
        limit = min(2.15, deadline - monotonic())
        if limit <= 0:
            break
        try:
            return attempt("tomtom", fetch, limit)
        except ProviderError as error:
            # No retry on read timeouts, quota, malformed replies or missing geometry.
            if (
                error.outcome not in {"transient", "network"}
                or state.get("route_retried")
                or deadline - monotonic() < 0.5
            ):
                break
            if has_request_context():
                g.route_retried = True
    return []
