"""Local incident drills. Only accept the exact Phase 3 demo project and bound ports."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import re
import time
from urllib.parse import urlencode
from urllib.request import urlopen

from observe import free, wait_for
from p2lib import ROOT, new_report, out, run, save, wait_ready
from p3lab import (
    PORT,
    PROJECT,
    FAV,
    complete,
    fault,
    inspect_lab,
    login,
    percentile,
    plan,
    request,
    require,
    stats,
)

TARGET = "FoodAppTargetDown"
DEGRADED = "FoodAppRouteDegraded"


def now():
    return datetime.now(timezone.utc).isoformat()


def elapsed(start):
    return round(time.monotonic() - start, 3)


def query(expr):
    url = "http://127.0.0.1:19090/api/v1/query?" + urlencode({"query": expr})
    with urlopen(url, timeout=2) as res:
        return json.load(res)["data"]["result"]


def firing(name):
    return bool(query('ALERTS{alertname="' + name + '",alertstate="firing"}'))


def up():
    return bool(query('up{job="foodapp"} == 1'))


def trace(rid):
    require(re.fullmatch("[a-f0-9]{32}", rid), "Invalid request ID")
    cid = inspect_lab()["api"]
    logs = out("docker", "logs", "--tail", "5000", cid)
    keys = (
        "utc",
        "event",
        "version",
        "request_id",
        "endpoint",
        "status",
        "elapsed_ms",
        "route_status",
        "outcome",
        "missing",
        "provider",
        "skipped",
    )
    rows = []
    for line in logs.splitlines():
        if line.startswith("{") and rid in line:
            item = json.loads(line)
            if item.get("request_id") == rid:
                rows.append({k: item[k] for k in keys if k in item})
    require(any(row["event"] == "http" for row in rows), "Unknown or expired ID")
    return rows


def recover():
    fault("healthy")
    return complete(login())


def s0():
    wait_for(up)
    wait_for(lambda: not firing(DEGRADED) and not firing(TARGET), 45)
    for name, ids in (("an", [1, 2, 3]), ("binh", [4, 5, 6])):
        token = login(name)
        code, data, *_ = request(FAV, token=token)
        require(
            code == 200 and [p["id"] for p in data["favorites"]] == ids,
            "Mixed profiles",
        )
        complete(token, ids)
    require(request("/metrics")[0] == 404, "Metrics exposed on API")
    return {"profiles": 2, "markers": 3, "points": 5, "alerts": 0}


def s1():
    token = login()
    wait_for(lambda: up() and not firing(DEGRADED), 45)
    fault("partial")
    start = time.monotonic()
    result = {"fault_utc": now(), "samples": []}
    for i in range(3):
        time.sleep(max(0, start + 3 * i - time.monotonic()))
        code, data, rid, t = plan(token)
        require(
            code == 200
            and data["route_status"] == "partial"
            and data["missing_segments"] == 1
            and data["route_coordinates"] == []
            and [p["id"] for p in data["route"]] == [1, 2, 3],
            "S1 partial geometry",
        )
        result["samples"].append(
            {
                "at": elapsed(start),
                "code": code,
                "id": rid,
                "duration": t,
                "missing": data["missing_segments"],
                "points": 0,
            }
        )
        if i < 2:
            require(not firing(DEGRADED), "Early alert")
            # Verify the actual gauge at the boundary, independently of scrape timing.
            cid = inspect_lab()["api"]
            raw = out(
                "docker",
                "exec",
                cid,
                "python",
                "-c",
                "from urllib.request import urlopen; print(urlopen('http://127.0.0.1:9100/metrics',timeout=2).read().decode())",
            )
            require("foodapp_route_degradation_threshold_met 0.0" in raw, "Early gauge")
            result["samples"][-1]["threshold"] = 0
    third = time.monotonic()
    wait_for(lambda: firing(DEGRADED), 30)
    result.update(
        alert_utc=now(), detection_s=elapsed(start), from_third_s=elapsed(third)
    )
    result["samples"][-1]["threshold"] = 1
    result["trace"] = trace(rid)
    require(
        any(
            row.get("provider") == "tomtom" and row["outcome"] == "empty"
            for row in result["trace"]
        ),
        "Missing TomTom evidence",
    )
    fault("healthy")
    restored = time.monotonic()
    result.update(
        restored_utc=now(),
        complete_id=complete(token),
        first_complete_s=elapsed(restored),
    )
    wait_for(lambda: up() and not firing(DEGRADED), 45)
    result.update(clear_utc=now(), clear_s=elapsed(restored))
    require(result["detection_s"] <= 30, "Exceeded 30s")
    return result


def s2():
    token = login()
    fault("drip")
    code, data, rid, seconds = plan(token)
    require(
        code == 200
        and data["route_status"] == "unavailable"
        and data["missing_segments"] == 2
        and not data["route_coordinates"]
        and seconds <= 5,
        "Drip deadline",
    )
    return {"drip_s": seconds, "trace": trace(rid), "missing": 2}


def s3():
    token = login()
    fixture = inspect_lab()["fixture"]

    def searches():
        values = []
        for _ in range(30):
            code, data, _, t = request("/api/search", {"query": "pho"}, token)
            require(
                code == 200 and sorted(p["id"] for p in data["places"]) == [1, 5],
                "Search unavailable",
            )
            values.append(t)
            time.sleep(0.05)
        return values

    data = {"normal": searches()}
    for mode, status in (("quota", 429), ("slow_chat", 504)):
        fault(mode)
        count = stats(fixture).get("chat", 0)
        with ThreadPoolExecutor(1) as pool:
            task = pool.submit(request, "/api/chat", {"message": "fixture"}, token)
            if mode == "slow_chat":
                time.sleep(0.1)
                data["concurrent"] = searches()
                require(not task.done(), "Search did not overlap slow chat")
            code, _, rid, t = task.result()
        attempts = stats(fixture)["chat"] - count
        require(
            code == status and attempts == 1 and t < 8,
            "Unexpected chat retry, status or duration",
        )
        data[mode] = dict(code=code, seconds=t, attempts=attempts, request_id=rid)
        recover()
    for key in ("normal", "concurrent"):
        data[key + "_p95"] = percentile(data[key])
    return data


def s4():
    token = login()
    code, body, *_ = request(FAV, token="invalid")
    require(code == 401 and "favorites" not in body, "Invalid token accepted")
    fault("auth")
    code, body, rid, _ = request(FAV, token=token)
    require(
        code == 503
        and "favorites" not in body
        and request("/api/demo/login", {"account": "binh"})[0] == 503,
        "Auth did not fail closed",
    )
    fault("healthy")
    other = login("binh")
    require(
        other != token
        and [p["id"] for p in request(FAV, token=other)[1]["favorites"]] == [4, 5, 6],
        "Profile crossover",
    )
    complete(other, [4, 5, 6])
    return {"denied": 401, "outage": 503, "new_session": 200, "request_id": rid}


def s5():
    ids = inspect_lab()
    wait_for(lambda: up() and not firing(TARGET))
    old = login()
    start = time.monotonic()
    result = {"stop_utc": now()}
    try:
        run("docker", "stop", "-t", "4", ids["api"])
        wait_for(lambda: firing(TARGET), 30)
        result.update(detection_s=elapsed(start), alert_utc=now())
    finally:
        require(inspect_lab(allow_stopped=True)["api"] == ids["api"], "API replaced")
        restored = time.monotonic()
        result["restart_utc"] = now()
        run("docker", "start", ids["api"])
        wait_ready(PORT)
        result.update(ready_s=elapsed(restored), ready_utc=now())
        require(request(FAV, token=old)[0] == 401, "Old session persisted")
        result.update(complete_id=complete(login()), first_complete_s=elapsed(restored))
        wait_for(lambda: up() and not firing(TARGET))
        result.update(clear_s=elapsed(restored), clear_utc=now())
    return result


def s6(report):
    project = PROJECT + "-restore"
    free(PORT + 1)
    require(not inspect_lab(project, allow_stopped=True), "Restore project occupied")
    image = out("docker", "inspect", "--format", "{{.Image}}", inspect_lab()["api"])
    require(
        image
        == out(
            "docker", "image", "inspect", "--format", "{{.Id}}", "foodapp-phase3:local"
        ),
        "Tag changed",
    )
    config = (
        (ROOT / "compose.phase3.yaml")
        .read_text(encoding="utf-8")
        .split("  prometheus:\n")[0]
    )
    config = config.replace("127.0.0.1:15530", "127.0.0.1:15531").replace(
        "./ops/", (ROOT / "ops").as_posix() + "/"
    )
    path = report / "restore.yaml"
    path.write_text(
        config + "networks:\n  providers: {internal: true}\n  monitoring: {}\n",
        encoding="utf-8",
    )
    args = [
        "docker",
        "compose",
        "-p",
        project,
        "--env-file",
        ".env.example",
        "-f",
        path,
    ]
    old = login()
    start = time.monotonic()
    try:
        run(*args, "up", "-d", "--no-build", "--pull", "never")
        wait_ready(PORT + 1)
        ready = elapsed(start)
        fresh = inspect_lab(project)
        require(
            out("docker", "inspect", "--format", "{{.Image}}", fresh["api"]) == image,
            "Restore image mismatch",
        )
        require(request(FAV, token=old, port=PORT + 1)[0] == 401, "Session was shared")
        rid = complete(login(port=PORT + 1), port=PORT + 1)
        return {
            "ready_s": ready,
            "first_complete_s": elapsed(start),
            "complete_id": rid,
            "prior_session": 401,
            "image": image,
        }
    finally:
        inspect_lab(project, allow_stopped=True)
        run(*args, "down", "--timeout", "5")


def incidents(all_scenarios):
    require("prometheus" in inspect_lab(), "Start Monitor or Full first")
    report = new_report("incidents")
    print("Evidence", report, flush=True)
    data = {}
    cases = [s0, s1, s2, s3, s4, s5, lambda: s6(report)]
    for i, case in enumerate(cases if all_scenarios else cases[:2]):
        key = f"S{i}"
        print(key, "running", flush=True)
        row = data[key] = dict(ok=False, start=now())
        try:
            recover()
            row.update(case())
            row.update(ok=True)
        finally:
            try:
                row["recovery_id"] = recover()
            except Exception:
                row["ok"] = False
                raise
            finally:
                row.update(end=now())
                save(report / "incidents.json", data)
        print(key, "PASS", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=("All", "TomTomPartial", "Recover", "EnablePartial", "Trace")
    )
    parser.add_argument("rid", nargs="?")
    args = parser.parse_args()
    if args.action == "Trace":
        print(json.dumps(trace(args.rid), indent=2))
    elif args.action == "Recover":
        print("complete", recover())
    elif args.action == "EnablePartial":
        fault("partial")
        print("Partial fixture active. Run incident.ps1 -Scenario Recover when done.")
    else:
        incidents(args.action == "All")
