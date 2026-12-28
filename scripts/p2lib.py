"""Shared tooling for the local, loopback-only FoodApp demo."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
WORK = Path(os.getenv("FOODAPP_WORK", ROOT / ".phase2")).resolve()
SCRIPTS = ROOT / "scripts"
PY = sys.executable
NPM = shutil.which("npm.cmd" if os.name == "nt" else "npm") or "npm"
VERSION = "v2"


def run(*args, cwd=ROOT, capture=False, env=None, timeout=360):
    return subprocess.run([str(a) for a in args], cwd=cwd, check=True, timeout=timeout,
                          env=env, stdout=subprocess.PIPE if capture else None,
                          text=True, encoding="utf-8", errors="replace").stdout


def out(*args, **kwargs):
    return run(*args, capture=True, **kwargs).strip()


def new_report(kind):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    result = WORK / "runs" / (stamp + "-" + kind)
    result.mkdir(parents=True)
    return result


def save(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    temp.replace(path)


PUBLIC_APP_IMAGES = {
    "assets/amthuc.jpg",
    "assets/avatar.png",
    "assets/banner.jpg",
    "assets/banner1.jpg",
    "assets/banner2.jpg",
    "assets/banner3.jpg",
    "assets/banner4.jpg",
    "assets/beef.jpg",
    "assets/buncacay.jpg",
    "assets/burger.png",
    "assets/coffee.jpg",
    "assets/comtam.jpg",
    "assets/dacsan.png",
    "assets/default_avatar.jpg",
    "assets/dessert.png",
    "assets/dochay.jpg",
    "assets/drink.png",
    "assets/fastfood_marker.png",
    "assets/login_signup.png",
    "assets/monnuoc.png",
    "assets/pizza.png",
    "assets/quanbatam.jpg",
    "assets/sushi.png",
}

def source(repo, copy_to=None):
    """Fingerprint the exact working source, including new files. Exclude personal data."""
    files = run("git", "ls-files", "--cached", "--others", "--exclude-standard", "-z",
                cwd=repo, capture=True).split("\0")
    digest = hashlib.sha256()
    count = 0
    for rel in sorted(set(files)):
        if not rel:
            continue
        file = repo / rel
        if not file.is_file():
            continue
        name = file.name.lower()
        if (name.startswith(".env") and name != ".env.example") or name.startswith("firebase_auth") or (
                file.suffix in {".pem",".key"} or "adminsdk" in name):
            raise RuntimeError("Unexpected credential filename among versioned source")
        public_image = rel in PUBLIC_APP_IMAGES and (repo/"App.jsx").is_file()
        if not public_image and Path(rel).parts[0] in {"data","static","assets","venv","node_modules",".expo",".phase2",".phase3"}:
            continue
        if file.is_symlink() or not file.resolve().is_relative_to(repo.resolve()):
            raise RuntimeError("Unexpected link in source")
        if not public_image and file.suffix.lower() not in {".js",".jsx",".cjs",".json",".py",".ps1",".yml",".yaml",
                                      ".txt",".md",".ini",".toml",".sh"} and name not in {
                "dockerfile","dockerfile.local","dockerfile.local.dockerignore",".dockerignore",".gitignore",".env.example"}:
            continue
        digest.update(rel.encode()+b"\0"+hashlib.sha256(file.read_bytes()).digest())
        count += 1
        if copy_to:
            target = copy_to / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file, target)
    return {"head":out("git","rev-parse","HEAD",cwd=repo),
            "dirty":bool(out("git","status","--porcelain",cwd=repo)),
            "source_sha256":digest.hexdigest(),"files":count}


def contracts(frontend):
    base = {name+suffix for name in ("favorites","request","error","route")
            for suffix in (".json",".schema.json")}
    versions = {"v1": base, "v2": base | {"partial.json","unavailable.json"}}
    for version, required in versions.items():
        def canonical(repo):
            return {p.name:json.loads(p.read_text(encoding="utf-8"))
                    for p in (repo/"contracts"/version).glob("*.json")}
        expected = canonical(ROOT)
        if expected.keys()!=required or expected!=canonical(frontend):
            raise RuntimeError(f"Frontend/backend contract {version} mismatch")
    return VERSION


def image_id(ref):
    return out("docker","image","inspect","--format","{{.Id}}",ref)


def scan(image, report):
    run("trivy","image","--cache-dir",WORK / "trivy","--scanners","vuln",
        "--image-src","docker","--severity","HIGH,CRITICAL","--exit-code","1","--no-progress",
        "--format","json","--output",report / "trivy.json",image,timeout=420)


def wait_ready(port, seconds=30):
    from smoke import call
    end = time.monotonic()+seconds
    reason = "No response"
    while time.monotonic()<end:
        try:
            if call(port,"/health/ready",timeout=1)=={"mode":"demo","status":"ready"}:
                return
        except (OSError,ValueError,RuntimeError) as error:
            reason=str(error)
        time.sleep(.3)
    raise RuntimeError(f"Readiness failed: {reason}")
