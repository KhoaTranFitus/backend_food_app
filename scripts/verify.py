"""Run the same checks locally on isolated source snapshots before preparing a release."""
import argparse
import json
import os
import subprocess
import time
import shutil
from pathlib import Path
from contextlib import contextmanager
from tempfile import mkdtemp

from p2lib import (NPM, PY, ROOT, WORK, contracts, image_id, new_report, out,
                   run, save, scan, source, wait_ready)
from smoke import idle_regression


@contextmanager
def isolated():
    # Only the random directory created by this call can be cleaned up.
    path = Path(mkdtemp(prefix="p-", dir=WORK)).resolve()
    if path.parent != WORK.resolve():
        raise RuntimeError("Unexpected scratch directory")
    try:
        yield path
    finally:
        if path.is_symlink() or path.resolve() != path:
            raise RuntimeError("Scratch path was replaced")
        # Windows may hold deeply nested React Native directories briefly.
        cleanup = str(path)
        if os.name == "nt" and path.drive.endswith(":"):
            cleanup = "\\\\?\\" + cleanup
        for retry in range(5):
            try:
                shutil.rmtree(cleanup)
                break
            except FileNotFoundError:
                if path.exists():
                    raise
                break
            except OSError:
                if retry == 4:
                    raise
                time.sleep(.5*(retry+1))


def gate(report, name, *args, cwd=ROOT, **kwargs):
    start = time.monotonic()
    print(f"Checking {name} ...", flush=True)
    with (report / (name+".log")).open("w",encoding="utf-8") as f:
        result = subprocess.run([str(a) for a in args], cwd=cwd, timeout=600,
                                stdout=f,stderr=subprocess.STDOUT,**kwargs)
    if result.returncode:
        raise RuntimeError(f"Gate failed: {report / (name+'.log')}")
    print(f"PASS {name} {time.monotonic()-start:.2f}s", flush=True)


def mobile_checks(report, front):
    gate(report,"npm-ci",NPM,"ci","--ignore-scripts","--no-audit","--no-fund",cwd=front)
    gate(report,"eslint",NPM,"run","lint",cwd=front)
    gate(report,"jest",NPM,"test","--","--ci","--silent",cwd=front)
    for target in ("demo","ios58","main","local"):
        gate(report,"ios-"+target,NPM,"run","bundle:"+target,cwd=front)


def verify(fe):
    report = new_report("verify")
    print("Evidence",report,flush=True)
    os.environ.update(FOODAPP_MODE="test", EXPO_NO_DOTENV="1", EXPO_NO_TELEMETRY="1",
                      TRIVY_DISABLE_TELEMETRY="true", CI="1", PYTHONDONTWRITEBYTECODE="1")
    os.environ.pop("EXPO_PUBLIC_FOODAPP_MODE", None)
    save(WORK/"verified.json", {"verified": False, "attempt":report.name})
    if os.getenv("FOODAPP_RELEASE_LAB")=="phase3":
        gate(report,"rehearsal-import",PY,"-c","import sys; sys.path.insert(0, 'scripts'); import rehearse")
    with isolated() as clean:
        backend, frontend = clean / "backend", clean / "frontend"
        os.environ["FOODAPP_TMP"]=str(clean / "expo")
        manifest = {"backend":source(ROOT,backend),"frontend":source(fe,frontend),
                    "contract":contracts(fe),"frontend_path":str(fe),"created":time.time()}
        for repo in (ROOT,fe):
            gate(report,"whitespace-"+repo.name,"git","diff","--check","HEAD",cwd=repo)
        for repo in (backend,frontend):
            gate(report,"secrets-"+repo.name,"gitleaks","dir",".","--redact=100","--no-banner",cwd=repo)
            gate(report,"workflow-"+repo.name,"actionlint",".github/workflows/ci.yml",cwd=repo)
        gate(report,"dependencies",PY,"-m","pip","check",cwd=backend)
        gate(report,"ruff",PY,"-m","ruff","check","--no-cache","--select","E9,F63,F7,F82",".",cwd=backend)
        gate(report,"pytest",PY,"-m","pytest","-p","no:cacheprovider","-q",
             "--junitxml="+str(report / "pytest.xml"),cwd=backend)
        for script in ("check_demo","check_identity"):
            gate(report,script,PY,"-m","scripts."+script,cwd=backend)
        mobile_checks(report,frontend)
        prefix="foodapp-phase3" if os.getenv("FOODAPP_RELEASE_LAB")=="phase3" else "foodapp-phase2"
        tag=prefix+":check-"+report.name.split(".")[0].lower()+"-"+str(os.getpid())
        gate(report,"build","docker","build","--provenance=false","--label",
             "foodapp.source="+manifest["backend"]["source_sha256"],"-t",tag,".",cwd=backend)
        image=image_id(tag)
        cid=out("docker","run","--name","foodapp-check-"+str(os.getpid()),"-d",
                "--read-only","--tmpfs","/tmp:rw,noexec,nosuid,size=16m","--cap-drop","ALL",
                "--security-opt","no-new-privileges:true","-p","127.0.0.1::5000",image)
        try:
            port=int(out("docker","port",cid,"5000/tcp").rsplit(":",1)[1])
            wait_ready(port)
            idle_regression(port)
            gate(report,"acceptance",NPM,"run","demo:accept",cwd=frontend,
                 env={**os.environ,"FOODAPP_PORT":str(port)})
            gate(report,"demo-client",NPM,"run","demo:check",cwd=frontend,
                 env={**os.environ,"FOODAPP_PORT":str(port)})
            gate(report,"container",PY,"-m","scripts.check_container","--container",cid,
                 "--single-image",cwd=backend)
            scan(image,report)
        finally:
            run("docker","rm","-f",cid)
    if source(ROOT)!=manifest["backend"] or source(fe)!=manifest["frontend"]:
        raise RuntimeError("Source changed during verification, run again")
    manifest.update(image=image,tag=tag,verified=True)
    save(report / "manifest.json",manifest)
    save(WORK / "verified.json",manifest)
    print("PASS verified",image,report/"manifest.json")


def mismatch(fe):
    report=new_report("ContractMismatch")
    print("Evidence",report)
    with isolated() as clean:
        source(fe,clean)
        contracts(clean)
        gate(report,"npm-ci",NPM,"ci","--ignore-scripts","--no-audit","--no-fund",cwd=clean)
        v2=clean/"contracts/v2/partial.json"
        original=v2.read_bytes()
        broken=json.loads(original)
        broken["missing_segments"]=0
        save(v2,broken)
        try:
            contracts(clean)
        except RuntimeError:
            print("PASS v2 partial mismatch stopped")
        else:
            raise RuntimeError("v2 mismatch not detected")
        v2.write_bytes(original)
        path=clean/"contracts/v1/route.json"
        raw=path.read_bytes()
        broken=json.loads(raw)
        broken["routeCoordinates"]=broken.pop("route_coordinates")
        save(path,broken)
        try:
            contracts(clean)
        except RuntimeError:
            print("PASS mismatch stopped before release")
        else:
            raise RuntimeError("Mismatch not detected")
        log=report/"expected-failure.log"
        with log.open("w",encoding="utf-8") as f:
            test=subprocess.run([NPM,"run","test:contract","--","--silent"],cwd=clean,
                                stdout=f,stderr=subprocess.STDOUT, timeout=100)
        if test.returncode==0 or "route_coordinates" not in log.read_text(encoding="utf-8",errors="replace"):
            raise RuntimeError("Contract test did not identify missing route_coordinates")
        path.write_bytes(raw)
        contracts(clean)
        gate(report,"restored",NPM,"run","test:contract","--","--silent",cwd=clean)
        print("PASS restored contract, original source unchanged")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--frontend",type=Path,required=True)
    parser.add_argument("--mismatch",action="store_true")
    args=parser.parse_args()
    (mismatch if args.mismatch else verify)(args.frontend.resolve())
