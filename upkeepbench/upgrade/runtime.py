"""One fresh, non-networked container per installation and dependency version."""
from __future__ import annotations

from base64 import b64encode
from pathlib import Path
import subprocess
import uuid

from ..lab.execute import IMAGE
from ..lab.guest import canonical, parse
from .wheels import packages, verified, WHEELS


def result(row):
    if not isinstance(row, dict):
        raise RuntimeError("malformed result")
    if set(row) == {"raw"} and isinstance(row["raw"], str):
        try:
            value = parse(row["raw"])
            canonical(value)
            return {"value": value}
        except (RecursionError, ValueError):
            return {"error": "invalid output JSON"}
    if (set(row) not in ({"error"}, {"error", "detail"})
            or not isinstance(row.get("error"), str) or not row["error"]):
        raise RuntimeError("missing or contradictory result")
    return row


def execute(family, upgrade, files, requests, cache):
    labels = packages(family, upgrade)
    return run_pinned(labels, WHEELS, files, requests, cache)


def run_pinned(labels, lock, files, requests, cache):
    wheels = [[k, lock[k][2], b64encode(verified(k, cache, lock=lock)).decode()] for k in labels]
    payload = canonical(dict(wheels=wheels, files=files, requests=requests)).encode()
    name = "upkeep-upgrade-" + uuid.uuid4().hex
    script = Path(__file__).with_name("guest.py").read_text(encoding="utf8")
    cmd = [
        "docker", "run", "--rm", "--pull=never", "-i", "--name", name,
        "--network", "none", "--read-only", "--cap-drop", "ALL",
        "--user", "65534:65534", "--memory", "512m", "--pids-limit", "32", "--cpus", "1",
        "--security-opt", "no-new-privileges", "--tmpfs", "/tmp:rw,noexec,nosuid,size=96m",
        IMAGE, "python", "-I", "-B", "-S", "-c", script,
    ]
    try:
        proc = subprocess.run(cmd, input=payload, capture_output=True, timeout=45 + len(requests) * 8)
    except subprocess.TimeoutExpired as exc:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=15, check=False)
        raise RuntimeError("Docker timeout, incomplete run") from exc
    if proc.returncode:
        raise RuntimeError("Docker worker failed: " + proc.stderr[-900:].decode("utf8", "replace"))
    answer = parse(proc.stdout)
    if (answer.get("versions") != dict(k.split(":") for k in labels)
            or not answer.get("python", "").startswith("3.12.")
            or len(answer.get("results", [])) != len(requests)):
        raise RuntimeError("unexpected runtime or incomplete result")
    return [result(row) for row in answer["results"]]
