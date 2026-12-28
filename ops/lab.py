"""Mounted ONLY by compose.phase3.yaml. No arbitrary URL, passthrough or public controls."""

import os

import requests

if os.environ.get("FOODAPP_MODE") != "demo" or os.environ.get("FOODAPP_LAB") != "1":
    raise RuntimeError("Expected Phase 3 demo")

from App import app  # noqa: E402
from demo import api  # noqa: E402
from services import tomtom_service as routing  # noqa: E402

HOST = "http://fixture:8080"


class LocalOnly:
    RequestException = requests.RequestException

    @staticmethod
    def get(url, *, timeout, **kwargs):
        # Both frozen v1 and v2 call the same fixture. Never forward keys or headers.
        path = url.split("/calculateRoute/")[1].split("/")[0]
        return requests.get(
            HOST + "/route/" + path, timeout=timeout, allow_redirects=False
        )


routing.requests = LocalOnly()
routing.TOMTOM_API_KEY = "synthetic"
api.demo_segment = routing.get_route_coordinates
app.config["DEMO_PROVIDER"] = HOST
if hasattr(app, "extensions") and "telemetry" in app.extensions:
    from prometheus_client import start_http_server

    start_http_server(9100, registry=app.extensions["telemetry"].registry)
