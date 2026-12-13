"""Stateless output capture for reviewed fixtures and isolated candidate execution."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
from threading import BoundedSemaphore
import uuid
import warnings

from .spec import LAYERS
from .guest import _one, canonical, parse

IMAGE = "python@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89"

# Nested experiment pools can otherwise start two interpreters per outer worker.
# Only reviewed, deterministic repository fixtures enter this host-only path.
_fixture_slots = BoundedSemaphore(2)


def _fixture(job):
    with _fixture_slots:
        row = _one(job)
    if row != {"error": "skill timeout"}:
        return row
    warnings.warn("Trusted fixture timed out. Retrying once with a 30 s host limit.", RuntimeWarning)
    with _fixture_slots:
        # These reviewed self-tests include interpreter startup in elapsed time.
        # The Docker guest never enters this path and retains its 3 second limit.
        retry = _one(job, timeout=30)
    if retry == {"error": "skill timeout"}:
        raise RuntimeError("trusted fixture timed out twice, no score available")
    return retry


def _container(jobs):
    # A separate throwaway container per submitted snapshot. Nothing from the host is mounted.
    script = Path(__file__).with_name("guest.py").read_text(encoding="utf-8")
    name = "upkeep-lab-" + uuid.uuid4().hex
    cmd = [
        "docker", "run", "--rm", "-i", "--name", name, "--pull=never",
        "--network", "none", "--read-only", "--cap-drop", "ALL",
        "--user", "65534:65534", "--memory", "128m", "--pids-limit", "32", "--cpus", "1",
        "--security-opt", "no-new-privileges", "--tmpfs", "/tmp:rw,noexec,nosuid,size=8m",
        IMAGE, "python", "-I", "-B", "-S", "-c", script,
    ]
    try:
        proc = subprocess.run(cmd, input=canonical(jobs).encode(), capture_output=True,
                              timeout=30 + len(jobs) * 4, check=False)
    except subprocess.TimeoutExpired as exc:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=15, check=False)
        raise RuntimeError("Docker execution timed out, incomplete run") from exc
    if proc.returncode:
        raise RuntimeError(f"Docker worker failed: {proc.stderr[:800].decode('utf-8', 'replace')}")
    results = parse(proc.stdout)
    if not isinstance(results, list) or len(results) != len(jobs):
        raise RuntimeError("incomplete worker response")
    return results


def execute(jobs: list[tuple[dict, dict]], backend: str) -> list[dict]:
    """The host backend is reserved for source-controlled, reviewed fixtures."""
    inputs = [({k: state[k] for k in LAYERS}, request) for state, request in jobs]
    if backend == "docker":
        return _container(inputs)
    if backend != "fixture":
        raise ValueError(f"unknown execution backend: {backend}")
    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(_fixture, inputs))
