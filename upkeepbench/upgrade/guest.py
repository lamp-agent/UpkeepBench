"""Run inside one disposable Linux container. No labels or reference outputs."""
import base64
import hashlib
import importlib
import importlib.metadata
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

DEPS = "/tmp/deps"
ENTRY = ("import sys, runpy; sys.path.insert(0, '/tmp/deps'); "
         "runpy.run_path('skill.py', run_name='__main__')")


def install(wheels):
    sys.path.insert(0, DEPS)
    # Cache imports of the pinned dependencies once on the container's tmpfs.
    # The child process for every job still starts with -B and a new working directory.
    sys.dont_write_bytecode = False
    versions = {}
    for label, digest, data in wheels:
        raw = base64.b64decode(data, validate=True)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("wheel mismatch")
        with zipfile.ZipFile(io.BytesIO(raw)) as wheel:
            wheel.extractall(DEPS)
    for label, _, _ in wheels:
        module, version = label.split(":")
        lib = importlib.import_module({"beautifulsoup4": "bs4"}.get(module, module))
        actual = importlib.metadata.version(module)
        if actual != version or not Path(lib.__file__).is_relative_to(DEPS):
            raise RuntimeError("unexpected library")
        versions[module] = actual
    return versions


def evaluate(files, request):
    with tempfile.TemporaryDirectory(dir="/tmp") as cwd:
        for key in ("skill.py", "bindings.json", "memory.json"):
            Path(cwd, key).write_bytes(files[key].encode())
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            try:
                run = subprocess.run(
                    [sys.executable, "-I", "-S", "-B", "-X", "utf8", "-c", ENTRY],
                    cwd=cwd, input=json.dumps(request).encode(), stdout=out,
                    stderr=err, timeout=6, check=False)
            except subprocess.TimeoutExpired:
                return {"error": "timeout"}
            if run.returncode:
                err.seek(max(0, err.tell() - 600))
                return {"error": "skill failed", "detail": err.read(600).decode("utf8", "replace")}
            out.seek(0)
            raw = out.read(32769)
            if len(raw) > 32768:
                return {"error": "oversize output"}
            try:
                return {"raw": raw.decode()}
            except UnicodeDecodeError:
                return {"error": "invalid UTF-8"}


if __name__ == "__main__":
    payload = json.load(sys.stdin)
    versions = install(payload["wheels"])
    rows = [evaluate(payload["files"], request) for request in payload["requests"]]
    print(json.dumps({"versions": versions, "results": rows, "python": sys.version.split()[0]}))
