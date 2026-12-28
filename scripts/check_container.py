"""Phase 1 Docker checks. Run from the backend root after starting the demo."""
import argparse
import io
import time
import json
import secrets
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_FILES = {
    "App.py", "requirements-demo.txt", "requirements-container.txt",
    "core/search.py", "core/itinerary.py", "demo/__init__.py",
    "demo/api.py", "demo/main.py", "demo/places.json",
    "core/telemetry.py", "core/providers.py", "services/tomtom_service.py",
}
MARKER = ("P1_TEST_" + secrets.token_hex(16)).encode()


def docker(*args, **kwargs):
    result = subprocess.run(
        ["docker", *args], cwd=ROOT, check=True, timeout=240,
        stdout=kwargs.pop("stdout", subprocess.PIPE), **kwargs
    )
    return result.stdout


def test_context():
    # Only public demo inputs and synthetic decoys. Never send the working tree.
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz", format=tarfile.USTAR_FORMAT) as tar:
        for name in sorted(APP_FILES | {"Dockerfile", ".dockerignore"}):
            tar.add(ROOT / name, arcname=name, recursive=False)
        for name in (".env", "firebase_auth.json", "data/users.json", "core/.env",
                     "venv/marker.txt", "demo/debug.log", "routes/live.py"):
            entry = tarfile.TarInfo(name)
            entry.size = len(MARKER)
            tar.addfile(entry, io.BytesIO(MARKER))
    return buf.getvalue()


def check_stream(stream):
    tail = b""
    while chunk := stream.read(1024 * 1024):
        if MARKER in tail + chunk:
            raise RuntimeError("Synthetic marker found in an image")
        tail = chunk[-len(MARKER):]


def check_layers(title, command, data=None):
    # Read all image layers, including files later removed by other layers.
    found = set()
    with tempfile.TemporaryFile() as buf:
        docker(*command, stdout=buf, input=data)
        buf.seek(0)
        with tarfile.open(fileobj=buf, mode="r:*") as archive:
            manifest = json.load(archive.extractfile("manifest.json"))
            assert len(manifest) == 1
            image = manifest[0]
            check_stream(archive.extractfile(image["Config"]))
            assert image["Layers"], "Missing image layers"
            for layer in image["Layers"]:
                with tarfile.open(fileobj=archive.extractfile(layer), mode="r|*") as entries:
                    for entry in entries:
                        name = entry.name.removeprefix("./").lstrip("/")
                        if not entry.isdir() and name.startswith("app/"):
                            found.add(name[4:])
                        if entry.isfile():
                            check_stream(entries.extractfile(entry))
    assert found == APP_FILES, "Unexpected or missing /app files in image history"
    print(f"PASS {title}: {len(image['Layers'])} layers, {len(found)} app files, no marker")


def main():
    if not __debug__:
        raise RuntimeError("Run without Python optimization flags")
    parser = argparse.ArgumentParser()
    parser.add_argument("--container", help="Name or ID of a running demo container")
    parser.add_argument("--single-image", action="store_true", help="Skip the independent decoy build")
    args = parser.parse_args()
    cid = args.container or docker("compose", "--env-file", ".env.example", "-f", "compose.yaml",
                 "ps", "-q", "api").decode().strip()
    if not cid or "\n" in cid:
        raise RuntimeError("Start one FoodApp demo API with scripts/demo.ps1 -Engine Docker")
    deadline = time.monotonic() + 30
    while True:
        info = json.loads(docker("inspect", "--type", "container", cid))[0]
        if info["State"]["Health"]["Status"] == "healthy" or time.monotonic() >= deadline:
            break
        time.sleep(1)
    if "FOODAPP_MODE=demo" not in info["Config"]["Env"]:
        raise RuntimeError("Expected a demo container")
    assert info["State"]["Health"]["Status"] == "healthy"
    assert info["Config"]["User"] == "10001:10001"
    assert info["HostConfig"]["ReadonlyRootfs"]
    assert "ALL" in info["HostConfig"]["CapDrop"]
    assert "no-new-privileges:true" in info["HostConfig"]["SecurityOpt"]
    print("PASS health, non-root user, read-only root and restricted privileges")

    # Send an invalid synthetic token and a synthetic chat message inside the container.
    probe = b"""
import json, sys
from urllib.request import Request, urlopen
from urllib.error import HTTPError
base = 'http://127.0.0.1:5000'
marker = sys.stdin.read()
def call(path, payload=None, token=None):
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    body = json.dumps(payload).encode() if payload is not None else None
    with urlopen(Request(base + path, body, headers), timeout=5) as response:
        return json.load(response)
assert call('/health/ready')['mode'] == 'demo'
try:
    call('/api/profile', token=marker)
except HTTPError as exc:
    assert exc.code == 401
else:
    raise AssertionError('Invalid token accepted')
token = call('/api/demo/login', {'account':'an'})['token']
assert call('/api/chat', {'message':marker}, token)['user_message'] == marker
"""
    docker("exec", "-i", cid, "python", "-B", "-c", probe.decode(), input=MARKER)
    docker("exec", "-i", cid, "python", "-B", "-",
           input=(ROOT / "scripts/check_demo.py").read_bytes())
    output = docker("logs", cid, stderr=subprocess.STDOUT)
    assert MARKER not in output and b"Bearer demo-" not in output
    print("PASS demo checks in container and log redaction")
    check_layers("running image", ["image", "save", info["Image"]])
    if args.single_image:
        return
    check_layers("clean build with decoys", [
        "buildx", "build", "--progress=quiet", "--provenance=false",
        "--output=type=docker,dest=-", "-"
    ], test_context())


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(f"Docker {exc.cmd[1]} failed with status {exc.returncode}")
