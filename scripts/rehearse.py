"""Replay release/rollback with a copy of stable A. Never switch the original project."""

import json
import os

os.environ["FOODAPP_RELEASE_LAB"] = "phase3"
from deploy import (
    STABLE,
    CANDIDATE,
    PORTS,
    STATE,
    PENDING,
    compose,
    current,
    execute,
    prove,  # noqa:E402
    verified,
    validate,
    exclusive,
)
from p2lib import WORK, new_report, out, run, save  # noqa:E402
from observe import free  # noqa: E402
from p3lab import require  # noqa:E402
from smoke import check  # noqa:E402


def rehearse():
    require(
        STABLE == "foodapp-phase3-release" and set(PORTS.values()) == {15532, 15533},
        "Unsafe projects",
    )
    manifest = WORK / "verified.json"
    target = verified(manifest)
    baseline = json.loads((WORK / "baseline.json").read_text(encoding="utf-8"))
    ref = {"tag": "foodapp-phase2:stable-a", "image": baseline["image"]}
    validate(ref)
    original = out(
        "docker", "inspect", "--format", "{{.Id}} {{.Image}}", "foodapp-phase2-api-1"
    )
    require(original.endswith(" " + ref["image"]), "Different stable A")
    check(15500)
    report = new_report("release-lab")
    print(report, flush=True)
    with exclusive():
        require(
            not current(STABLE) and not current(CANDIDATE) and not PENDING.exists(),
            "Rehearsal occupied",
        )
        for port in PORTS.values():
            free(port)
        args, env = compose(report, STABLE, ref)
        prove(STABLE, ref)
        save(STATE, {"current": ref, "previous": None})
    try:
        for scenario in ("NotReady", "AfterSwitch", "Release", "Rollback"):
            execute(scenario, manifest)
            prove(STABLE, target if scenario == "Release" else ref)
        require(current(CANDIDATE) is None, "Leftover candidate")
    finally:
        if current(STABLE) and not PENDING.exists():
            run(*args, "down", "--timeout", "5", env=env, timeout=35)
        require(
            out(
                "docker",
                "inspect",
                "--format",
                "{{.Id}} {{.Image}}",
                "foodapp-phase2-api-1",
            )
            == original,
            "Original stable changed",
        )
        check(15500)
    save(
        report / "result.json",
        {"stable_unchanged": True, "old": ref["image"], "new": target["image"]},
    )


if __name__ == "__main__":
    rehearse()
