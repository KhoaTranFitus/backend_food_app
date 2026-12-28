"""Local release and fault drills. Operates only on the two named demo projects."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import threading
import time

from p2lib import ROOT, WORK, contracts, image_id, new_report, out, run, save, source, wait_ready
from smoke import call, check

REHEARSAL = os.getenv("FOODAPP_RELEASE_LAB") == "phase3"
STABLE = "foodapp-phase3-release" if REHEARSAL else "foodapp-phase2"
CANDIDATE = STABLE+"-check"
PORTS = {STABLE: 15532, CANDIDATE: 15533} if REHEARSAL else {STABLE: 15500, CANDIDATE: 15501}
STATE_DIR = WORK / "release-lab" if REHEARSAL else WORK
STATE = STATE_DIR / "stable.json"
PENDING = STATE_DIR / "pending.json"


@contextmanager
def exclusive():
    directory = STATE.parent
    directory.mkdir(exist_ok=True, parents=True)
    path = directory / "switch.lock"
    with path.open("x") as f:
        f.write(str(os.getpid()))
    try:
        yield
    finally:
        path.unlink()


def current(project):
    ids = out("docker", "ps", "-aq", "--filter", "label=com.docker.compose.project="+project).split()
    if not ids:
        return None
    if len(ids) != 1:
        raise RuntimeError("Unexpected Compose project, nothing changed")
    info = json.loads(out("docker", "inspect", ids[0]))[0]
    config = info["Config"]
    bind = info["HostConfig"]["PortBindings"]
    if (config["Labels"].get("com.docker.compose.service") != "api" or
            not valid_tag(config["Image"]) or
            "FOODAPP_MODE=demo" not in config["Env"] or
            bind != {"5000/tcp":[{"HostIp":"127.0.0.1","HostPort":str(PORTS[project])}]}):
        raise RuntimeError("Refusing to replace an unrelated service")
    return {"image":info["Image"], "tag":config["Image"], "container":info["Id"]}


def valid_tag(tag):
    if REHEARSAL:
        return tag=="foodapp-phase2:stable-a" or re.fullmatch(r"foodapp-phase3:check-[a-z0-9_.-]+",tag)
    return re.fullmatch(r"foodapp-phase2:[a-z0-9_.-]+",tag)


def validate(ref):
    if not valid_tag(ref["tag"]):
        raise RuntimeError("Invalid image tag")
    if image_id(ref["tag"]) != ref["image"]:
        raise RuntimeError("Image missing or tag changed")


def verified(path):
    m = json.loads(path.read_text(encoding="utf-8"))
    if not m.get("verified") or m != json.loads((WORK/"verified.json").read_text(encoding="utf-8")):
        raise RuntimeError("Expected latest passed verification")
    front = Path(m["frontend_path"])
    if m["backend"] != source(ROOT) or m["frontend"] != source(front) or contracts(front) != m["contract"]:
        raise RuntimeError("Source or contract changed since verification")
    validate(m)
    return m


def compose(report, project, ref, fault=None):
    validate(ref)
    config = {"image":ref["tag"],"pull_policy":"never"}
    if fault:
        data = json.loads((ROOT/"demo/places.json").read_text(encoding="utf-8"))
        if fault == "NotReady":
            data = []
        elif fault == "AfterSwitch":
            # "pho" also matches the soup category. Keep IDs/count valid but corrupt
            # names to prove that our semantic check detects incorrect data.
            for place in data:
                place["name"] = "Drill"
        else:
            raise ValueError("Unsupported fault")
        fixture = report / "fault.json"
        save(fixture,data)
        config["volumes"]=[{"type":"bind","source":fixture.as_posix(),
                             "target":"/app/demo/places.json","read_only":True}]
    patch=report/(project+("-fault" if fault else "")+".json")
    save(patch,{"services":{"api":config}})
    env={**os.environ,"FOODAPP_HOST":"127.0.0.1","FOODAPP_PORT":str(PORTS[project])}
    args=["docker","compose","-p",project,"--env-file",".env.example","-f","compose.yaml","-f",patch]
    run(*args,"up","-d","--no-build","--no-deps","--pull","never","api",env=env,timeout=60)
    if current(project)["image"] != ref["image"]:
        raise RuntimeError("Running image ID differs")
    return args,env


def prove(project, expected):
    wait_ready(PORTS[project])
    check(PORTS[project])
    if current(project)["image"] != expected["image"]:
        raise RuntimeError("Image verification failed")


def preflight(report, ref, fault):
    if current(CANDIDATE):
        raise RuntimeError("Existing candidate detected")
    settings = None
    try:
        settings = compose(report,CANDIDATE,ref,fault)
        if fault == "NotReady":
            # Require a real HTTP 503. A Docker/network error does not count.
            deadline=time.monotonic()+30
            while time.monotonic() < deadline:
                try:
                    call(PORTS[CANDIDATE],"/health/ready",timeout=1)
                except OSError:
                    time.sleep(.3)
                    continue
                except RuntimeError as e:
                    if str(e).endswith("HTTP 503"):
                        return False
                    raise
                raise RuntimeError("Broken readiness unexpectedly returned 200")
            raise RuntimeError("No 503 received")
        prove(CANDIDATE,ref)
        return True
    finally:
        if settings:
            args,env=settings
            run(*args,"down","--timeout","5",env=env,timeout=35)


def monitor(done, samples):
    start=time.monotonic()
    while not done.is_set():
        at=round(time.monotonic()-start,3)
        try:
            ok=call(PORTS[STABLE],"/health/ready",timeout=.45).get("status")=="ready"
        except Exception:
            ok=False
        samples.append([at,ok])
        done.wait(.25)


def switch(report, scenario, target, result):
    old=current(STABLE)
    if not old:
        if scenario!="Release":
            raise RuntimeError("Start a verified stable demo first")
        preflight(report,target,None)
        compose(report,STABLE,target)
        prove(STABLE,target)
        save(STATE,{"current":target,"previous":None})
        result["outcome"]="initial-release"
        return
    validate(old)
    prove(STABLE,old)
    if old["image"] == target["image"]:
        raise RuntimeError("Need two distinct images for a transition")
    result.update(previous=old["image"],candidate=target["image"])
    if scenario!="Rollback":
        ready=preflight(report,target,"NotReady" if scenario=="NotReady" else None)
        if not ready:
            prove(STABLE,old)
            if current(STABLE)["container"]!=old["container"]:
                raise RuntimeError("Baseline restarted unexpectedly")
            result.update(outcome="blocked-before-switch",candidate_status=503,stable_unchanged=True)
            return
    previous=old
    if STATE.exists():
        saved=json.loads(STATE.read_text(encoding="utf-8"))["current"]
        if saved["image"]==old["image"]:
            previous=saved
    save(PENDING,{"previous":previous,"target":target})
    try:
        compose(report,STABLE,target,"AfterSwitch" if scenario=="AfterSwitch" else None)
        prove(STABLE,target)
        if scenario=="AfterSwitch":
            raise RuntimeError("Expected fault was not observed")
    except Exception as error:
        detected=time.monotonic()
        result["trigger"]=str(error)[:150]
        compose(report,STABLE,previous)
        prove(STABLE,previous)
        result["recovery_seconds"]=round(time.monotonic()-detected,3)
        result["under_60s"]=result["recovery_seconds"]<60
        result["outcome"]="auto-rollback"
        PENDING.unlink()
        if scenario!="AfterSwitch" or str(error)!="Search or favorite mismatch":
            raise
        return
    save(STATE,{"previous":previous,"current":target})
    PENDING.unlink()
    result["outcome"]="manual-rollback" if scenario=="Rollback" else "released"


def execute(scenario, manifest):
    with exclusive():
        if PENDING.exists():
            raise RuntimeError("Unfinished switch. Inspect pending.json and container before recovery.")
        if scenario=="Rollback":
            state=json.loads(STATE.read_text(encoding="utf-8"))
            if not state.get("previous") or current(STABLE)["image"]!=state["current"]["image"]:
                raise RuntimeError("No matching previous release")
            target=state["previous"]
            validate(target)
        else:
            target=verified(manifest)
        report=new_report(scenario)
        result={"scenario":scenario,"utc":datetime.now(timezone.utc).isoformat(),
                "target":target,"ports":PORTS,"ok":False}
        samples=[]
        done=threading.Event()
        thread=threading.Thread(target=monitor,args=(done,samples),daemon=True)
        thread.start()
        start=time.monotonic()
        try:
            switch(report,scenario,target,result)
            result["final"]=current(STABLE)["image"]
            result["ok"]=True
        finally:
            done.set()
            thread.join(2)
            result["duration_seconds"]=round(time.monotonic()-start,3)
            result["readiness_failures"]=sum(not v for t,v in samples)
            result["unready_estimate_seconds"]=round(sum(
                b[0]-a[0] for a,b in zip(samples,samples[1:]) if not a[1]),3)
            save(report/"readiness.json",samples)
            save(report/"release.json",result)
            print("Evidence",report,flush=True)
            print({k:result[k] for k in ("ok","outcome","recovery_seconds","readiness_failures",
                  "unready_estimate_seconds","final") if k in result},flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("scenario",choices=["NotReady","AfterSwitch","Release","Rollback"])
    parser.add_argument("--manifest",type=Path,default=WORK/"verified.json")
    opts=parser.parse_args()
    execute(opts.scenario,opts.manifest.resolve())
