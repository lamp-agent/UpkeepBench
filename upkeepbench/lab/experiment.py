"""Frozen panels, controlled interventions and audit-friendly trial records."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import platform
import subprocess
import tempfile
import time

from .catalog import VERSION, build, hash_value
from .execute import IMAGE
from .guest import canonical, parse
from .session import Session, replay_log
from .spec import LAYERS
from .stats import summarize

POLICIES = ("hold", "reference", "memory_only", "skill_only", "binding_only", "one_file")


def diagnostic(case, policy: str):
    """Privileged component interventions. Never presented as competing solvers."""
    if policy not in POLICIES:
        raise ValueError("unknown policy")
    retain = {"hold": (), "reference": LAYERS, "memory_only": LAYERS[:1],
              "skill_only": LAYERS[1:2], "binding_only": LAYERS[2:],
              "one_file": [k for k in LAYERS if k in case.reference][:1]}[policy]
    actions = [{"op": "write", "file": k, "text": case.reference[k]}
               for k in retain if k in case.reference]
    return actions + [{"op": "commit" if actions else "hold"}]


def interactive(case, key, seed, mode, cmd, timeout):
    """Use the same working directory within one episode. Supply prior actions with each turn."""
    session = Session(case, mode, "docker")
    input_size, output_size = 0, 0
    with tempfile.TemporaryDirectory(prefix="upkeep-adapter-") as directory:
        while not session.finished:
            payload = (canonical(session.request()) + "\n").encode()
            input_size += len(payload)
            try:
                run = subprocess.run(cmd, input=payload, capture_output=True, cwd=directory,
                                      timeout=timeout, check=False)
                output_size += len(run.stdout)
                if run.returncode or len(run.stdout) > 150000:
                    session.error = "adapter error or oversize response"
                    break
                action = parse(run.stdout)
                canonical(action)
            except subprocess.TimeoutExpired:
                session.error = "adapter timeout"
                break
            except (ValueError, RecursionError):
                session.error = "invalid adapter JSON"
                break
            session.step(action)
    session.finished = True
    row = session.evaluate(key, seed)
    row.update(request_bytes=input_size, response_bytes=output_size)
    return row


def experiment(*, seed: int, split: str, workers: int, mode: str = "standard",
               policy: str | None = None, submissions: dict | None = None,
               cmd: list[str] | None = None, timeout: int = 60,
               container: bool = False, label: str = "", stress: bool = False) -> dict:
    if sum(x is not None for x in (policy, submissions, cmd)) != 1:
        raise ValueError("specify one source of actions")
    if not 1 <= workers <= 12 or timeout < 1:
        raise ValueError("expected 1-12 workers and a positive per-call timeout")
    if not policy and not label.strip():
        raise ValueError("give each solver a label and revision")
    cases = build(seed, split)
    if stress:
        from .stress import extend
        cases = extend(cases)
    if submissions is not None and submissions.keys() != cases.keys():
        raise ValueError("submission IDs differ from this panel")
    backend = "docker" if container or policy is None else "fixture"

    def trial(key):
        start = time.perf_counter()
        case = cases[key]
        if cmd is not None:
            row = interactive(case, key, seed, mode, cmd, timeout)
        else:
            actions = diagnostic(case, policy) if policy else submissions[key]
            row = replay_log(case, key, seed, actions, mode, backend)
        row["elapsed_s"] = round(time.perf_counter() - start, 4)
        return row

    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(trial, cases))
    return {
        "protocol": VERSION, "panel_sha256": hash_value(list(cases)), "seed": seed,
        "checks_sha256": checks_hash(cases), "stress": stress,
        "split": split, "mode": mode, "backend": backend,
        "image": IMAGE if backend == "docker" else None,
        "host_python": platform.python_version(), "host_os": platform.system(),
        "policy": policy or label, "source": "diagnostic" if policy else "adapter" if cmd else "offline",
        "workers": workers, "elapsed_s": round(time.perf_counter() - start, 4),
        "summary": summarize(rows), "rows": rows,
    }


def checks_hash(cases):
    from dataclasses import asdict
    return hash_value({k: [asdict(c) for c in v.checks] for k, v in cases.items()})


def save(path: Path, result: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps(result, ensure_ascii=True, allow_nan=False, indent=2)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(body + "\n")
