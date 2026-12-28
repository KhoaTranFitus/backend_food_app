"""Loopback-only client. Never serialize tokens, query strings or response bodies."""

import http.client
import json
import math
import time

from p2lib import out

PROJECT = "foodapp-phase3"
PORT = 15530
ROUTE = "/api/chatbot/create-route"
FAV = "/api/chatbot/favorites-for-route"


def require(value, message):
    if not value:
        raise RuntimeError(message)


def inspect_lab(project=PROJECT, baseline=False, allow_stopped=False):
    require(project in (PROJECT, PROJECT + "-restore"), "Unexpected project")
    containers = {}
    ids = out(
        "docker", "ps", "-aq", "--filter", "label=com.docker.compose.project=" + project
    ).split()
    if not ids:
        return {}
    for info in json.loads(out("docker", "inspect", *ids)):
        cfg = info["Config"]
        service = cfg["Labels"]["com.docker.compose.service"]
        require(
            service not in containers
            and cfg["Labels"]["com.docker.compose.project"] == project,
            "Duplicate or unexpected container",
        )
        ports = {
            "api": (5000, PORT if project == PROJECT else PORT + 1),
            "prometheus": (9090, 19090),
            "grafana": (3000, 13000),
        }
        bind = {}
        if service in ports:
            src, dest = ports[service]
            bind = {f"{src}/tcp": [{"HostIp": "127.0.0.1", "HostPort": str(dest)}]}
        require(
            (info["HostConfig"]["PortBindings"] or {}) == bind,
            "Unexpected port mapping",
        )
        if service in ("api", "fixture"):
            require(
                cfg["Image"]
                == "foodapp-phase3:" + ("baseline" if baseline else "local")
                and "FOODAPP_MODE=demo" in cfg["Env"],
                "Not the intended demo",
            )
            if service == "api":
                require("FOODAPP_LAB=1" in cfg["Env"], "Lab disabled")
        else:
            require(
                service in ("grafana", "prometheus")
                and cfg["Image"].startswith(
                    "grafana/grafana:" if service == "grafana" else "prom/prometheus:"
                ),
                "Unknown service",
            )
        require(info["State"]["Running"] or allow_stopped, "Stopped service")
        containers[service] = info["Id"]
    return containers


def fault(mode, baseline=False):
    require(
        mode in ("partial", "healthy", "slow", "auth", "quota", "slow_chat", "drip"),
        "Unknown mode",
    )
    ids = inspect_lab(baseline=baseline)
    require({"api", "fixture"} <= ids.keys(), "Start Phase 3 first")
    out(
        "docker",
        "exec",
        ids["fixture"],
        "python",
        "-c",
        "import pathlib,sys; p=pathlib.Path('/tmp/next'); p.write_text(sys.argv[1]); p.replace('/tmp/mode')",
        mode,
    )


def stats(cid):
    return json.loads(
        out(
            "docker",
            "exec",
            cid,
            "python",
            "-c",
            "from urllib.request import urlopen; print(urlopen('http://127.0.0.1:8080/stats',timeout=2).read().decode())",
        )
    )


def request(path, data=None, token=None, port=PORT, timeout=15, version=2):
    headers = {"Content-Type": "application/json", "X-FoodApp-Contract": str(version)}
    if token:
        headers["Authorization"] = "Bearer " + token
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    start = time.monotonic()
    try:
        conn.request(
            "GET" if data is None else "POST",
            path,
            json.dumps(data) if data is not None else None,
            headers,
        )
        res = conn.getresponse()
        body = json.loads(res.read())
        return (
            res.status,
            body,
            res.getheader("X-Request-ID"),
            round(time.monotonic() - start, 5),
        )
    finally:
        conn.close()


def login(name="an", port=PORT):
    code, body, *_ = request("/api/demo/login", {"account": name}, port=port)
    require(
        code == 200
        and body["user"]["uid"] == name
        and body["token"].startswith("demo-"),
        "Login failed",
    )
    return body["token"]


def plan(token, ids=(1, 2, 3), **kwargs):
    return request(ROUTE, {"restaurant_ids": ids}, token, **kwargs)


def complete(token, ids=(1, 2, 3), port=PORT):
    status, data, rid, elapsed = plan(token, ids, port=port)
    require(
        status == 200
        and data["route_status"] == "complete"
        and data["missing_segments"] == 0
        and len(data["route_coordinates"]) == 5
        and [r["id"] for r in data["route"]] == list(ids),
        "Expected complete itinerary",
    )
    return rid


def percentile(values, q=0.95):
    return sorted(values)[math.ceil(len(values) * q) - 1]
