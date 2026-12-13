"""Cold forms and trusted one-observation CLI adapters for trajectory collection."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import tempfile
import time

from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from .engine import trajectory
from .panel import manifest


class NextObservation(Exception):
    pass


def _advance(s, prior, mode):
    iterator = iter(prior)

    def decide(obs):
        try:
            row = next(iterator)
        except StopIteration:
            raise NextObservation(obs) from None
        if row["observation_sha256"] != hash_value(obs):
            raise ValueError("prior decisions changed")
        return row["reply"]
    try:
        trajectory(s, agent=decide, mode=mode)
    except NextObservation as prompt:
        return prompt.args[0]
    raise ValueError("trajectory already complete")


def form(panel, folder: Path, stage: int, mode="standard", label="offline"):
    """Return one packet or, after ten rounds, an action log. No task programs run."""
    if type(stage) is not int or not 0 <= stage <= 10:
        raise ValueError("choose stage 0 through 10")
    if not label.strip():
        raise ValueError("empty trial label")
    logs = {s.name: [] for s in panel}
    info = manifest(panel)
    for i in range(stage + 1):
        if i == 10:
            return {"manifest": info, "actions": logs, "label": label, "mode": mode}
        mapping = {}
        for s in panel:
            obs = _advance(s, logs[s.name], mode)
            key = hash_value([info["panel_sha256"], mode, i, s.name, obs])[:20]
            mapping[key] = (s.name, obs)
        packet = {k: mapping[k][1] for k in sorted(mapping)}
        if i == stage:
            return packet
        actual = parse((folder / f"packet-{i}.json").read_bytes())
        if canonical(packet) != canonical(actual):
            raise ValueError(f"packet {i} does not match trajectory")
        replies = parse((folder / f"answers-{i}.json").read_bytes())
        if not isinstance(replies, dict) or replies.keys() != mapping.keys():
            raise ValueError(f"incomplete or unrecognized answers at stage {i}")
        for key, (name, obs) in mapping.items():
            logs[name].append({"observation_sha256": hash_value(obs), "reply": replies[key]})


def invoke(cmd, obs, timeout):
    # A new process and working directory per decision. The host command is trusted.
    with tempfile.TemporaryDirectory(prefix="field-adapter-") as tmp:
        payload = canonical(obs).encode()
        meta = {"request_bytes": len(payload)}
        start = time.perf_counter()
        try:
            run = subprocess.run(cmd, cwd=tmp, input=payload, capture_output=True,
                                 timeout=timeout, check=False)
            meta.update(response_bytes=len(run.stdout), exit_code=run.returncode)
            if run.returncode or len(run.stdout) > 300000:
                raise ValueError("adapter error")
            result = parse(run.stdout)
            canonical(result)
        except (subprocess.TimeoutExpired, ValueError, RecursionError) as exc:
            result = None
            meta["error"] = type(exc).__name__
        meta["seconds"] = round(time.perf_counter() - start, 4)
        return result, meta


def collect(panel, *, label, mode, cmd, timeout=90):
    if not label.strip() or not cmd or timeout < 1:
        raise ValueError("supply a labeled adapter and positive timeout")
    telemetry, logs = [], {}

    def decide(obs):
        result, entry = invoke(cmd, obs, timeout)
        telemetry.append(entry)
        return result
    for s in panel:
        logs[s.name] = trajectory(s, agent=decide, mode=mode)["actions"]
    return {"manifest": manifest(panel), "actions": logs, "label": label,
            "mode": mode, "calls": telemetry}
