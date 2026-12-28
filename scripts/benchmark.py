"""Matched S2 experiment. Use the same fixture, concurrency and clock for both arms."""

import argparse
import csv
from concurrent.futures import ThreadPoolExecutor

from p2lib import new_report, out, save
from p3lab import inspect_lab, fault, stats, login, plan, require, percentile


def summary(rows):
    times = [r["seconds"] for r in rows]
    return dict(
        n=len(rows),
        p50=percentile(times, 0.5),
        p95=percentile(times),
        ordered=sum(r["ordered"] for r in rows),
        timeouts=sum(r["code"] == 0 for r in rows),
        http200=sum(r["code"] == 200 for r in rows),
        drawn=sum(r["points"] > 0 for r in rows),
        complete=sum(r["status"] == "complete" for r in rows),
    )


def benchmark(arm, runs, count):
    before = arm == "before"
    lab = inspect_lab(baseline=before)
    require(
        set(lab) == {"api", "fixture"} and runs > 0 and count > 0, "Use light profile"
    )
    report = new_report(arm)
    print(report, flush=True)
    fault("healthy", before)
    token = login()

    def measure(i):
        try:
            code, data, rid, t = plan(token)
        except TimeoutError:
            code, data, t = 0, {}, 15
        return dict(
            sample=i,
            code=code,
            seconds=t,
            points=len(data.get("route_coordinates", [])),
            status=data.get("route_status", "v1" if code == 200 else "error"),
            ordered=[p["id"] for p in data.get("route", [])] == [1, 2, 3],
        )

    data = dict(
        arm=arm,
        clients=2,
        client_timeout=15,
        fixture_delay=3,
        upstream_status=504,
        image=out("docker", "inspect", "--format", "{{.Image}}", lab["api"]),
        warmup=[measure(i) for i in range(2)],
        runs=[],
    )
    require(all(r["ordered"] and r["points"] == 5 for r in data["warmup"]), "S0 failed")
    rows = []
    try:
        fault("partial", before)
        data["partial"] = measure(0)
        require(data["partial"]["points"] == (4 if before else 0), "S1 failed")
        fault("slow", before)
        with ThreadPoolExecutor(2) as pool:
            for run in range(1, runs + 1):
                start = stats(lab["fixture"])["route"]
                batch = [
                    dict(run=run, **r) for r in pool.map(measure, range(1, count + 1))
                ]
                rows.extend(batch)
                calls = stats(lab["fixture"])["route"] - start
                data["runs"].append(dict(run=run, calls=calls, **summary(batch)))
                with (report / "samples.csv").open(
                    "w", encoding="utf-8", newline=""
                ) as f:
                    writer = csv.DictWriter(f, fieldnames=list(rows[0]))
                    writer.writeheader()
                    writer.writerows(rows)
                save(report / "benchmark.json", data)
                print(data["runs"][-1], flush=True)
    finally:
        fault("healthy", before)
        data["recovered"] = measure(0)
        save(report / "benchmark.json", data)
        require(
            data["recovered"]["points"] == 5 and data["recovered"]["ordered"],
            "S2 recovery failed",
        )
    data["pooled"] = summary(rows)
    data["calls"] = sum(batch["calls"] for batch in data["runs"])
    data["pass"] = all(
        r["code"] == 200
        and r["ordered"]
        and (
            r["points"] == 3
            if before
            else r["points"] == 0 and r["status"] == "unavailable"
        )
        for r in rows
    ) and (before or data["pooled"]["p95"] <= 5)
    save(report / "benchmark.json", data)
    print(data["pooled"], flush=True)
    require(data["pass"], "S2 failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("arm", choices=["before", "after"])
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--requests", type=int, default=30)
    args = parser.parse_args()
    benchmark(args.arm, args.runs, args.requests)
