"""Compose control for a local single-worker demo, never the stable release."""

import argparse
import os
import secrets
import socket
import time
from urllib.request import urlopen

from p2lib import WORK, out, run, wait_ready
from p3lab import PROJECT, PORT, complete, inspect_lab, login, require

STACK = [
    "docker",
    "compose",
    "--env-file",
    ".env.example",
    "-p",
    PROJECT,
    "-f",
    "compose.phase3.yaml",
]
SERVICES = {"Light": [], "Monitor": ["prometheus"], "Full": ["prometheus", "grafana"]}
PORTS = {"api": PORT, "prometheus": 19090, "grafana": 13000}


def free(port):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", port))


def wait_for(fn, seconds=35):
    start = time.monotonic()
    while time.monotonic() - start < seconds:
        try:
            if fn():
                return round(time.monotonic() - start, 3)
        except (OSError, ValueError):
            pass
        time.sleep(0.35)
    raise RuntimeError("Timed out waiting for local service")


def healthy(port, path):
    with urlopen(f"http://127.0.0.1:{port}" + path, timeout=2) as response:
        return response.status == 200


def observe(action, profile):
    os.environ["FOODAPP_WORK"] = str(WORK)
    ids = inspect_lab(allow_stopped=True)
    if action == "Stop":
        if ids:
            run(*STACK, "--profile", "full", "down", "--timeout", "8")
        require(not inspect_lab(allow_stopped=True), "Project still present")
        print("Phase 3 stopped. Metrics volume retained.")
        return
    args = STACK + ([] if profile == "Light" else ["--profile", profile.lower()])
    run(*args, "config", "--quiet")
    for name in ["api", *SERVICES[profile]]:
        if name not in ids:
            free(PORTS[name])
    print("Ready", profile, "running", sorted(ids), flush=True)
    if action == "Check":
        return
    WORK.mkdir(parents=True, exist_ok=True)
    if profile == "Full":
        password = WORK / "grafana-password.txt"
        if not password.exists():
            with password.open("x", encoding="ascii") as f:
                f.write(secrets.token_urlsafe(32))
        print("Local admin password file:", password)
    if set(ids) - {"api", "fixture", *SERVICES[profile]}:
        raise RuntimeError("Use Stop before reducing profile")
    run(*args, "build", "--provenance=false", "api")
    for service in SERVICES[profile]:
        run(*args, "pull", "--policy", "missing", service)
    image = out(
        "docker", "image", "inspect", "--format", "{{.Id}}", "foodapp-phase3:local"
    )
    if any(
        out("docker", "inspect", "--format", "{{.Image}}", ids[s]) != image
        for s in ("api", "fixture")
        if s in ids
    ):
        run(
            *args,
            "up",
            "-d",
            "--no-build",
            "--pull",
            "never",
            "--force-recreate",
            "fixture",
            "api",
        )
    run(
        *args,
        "up",
        "-d",
        "--no-build",
        "--pull",
        "never",
        "--wait",
        "--wait-timeout",
        "45",
    )
    wait_ready(PORT)
    complete(login())
    if "prometheus" in SERVICES[profile]:
        wait_for(lambda: healthy(19090, "/-/ready"))
    if profile == "Full":
        wait_for(lambda: healthy(13000, "/api/health"), 60)
    ids = inspect_lab()
    print(
        out(
            "docker",
            "stats",
            "--no-stream",
            "--format",
            "{{.Name}} {{.MemUsage}}",
            *ids.values(),
        )
    )
    print("PASS", profile)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["Start", "Stop", "Check"])
    parser.add_argument("profile", choices=SERVICES)
    args = parser.parse_args()
    observe(args.action, args.profile)
