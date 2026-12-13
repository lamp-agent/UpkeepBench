"""Loopback-only single-shot acquisition. Interrupted runs can resume a completed prefix."""
from __future__ import annotations

from http.client import HTTPConnection
from hashlib import sha256
import json
from pathlib import Path

from ..lab.guest import canonical, parse
from .protocol import check_records


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8", newline="\n") as handle:
        print(json.dumps(data, ensure_ascii=True, allow_nan=False, indent=2), file=handle)


def query(job, port):
    conn = HTTPConnection("127.0.0.1", port, timeout=240)
    try:
        conn.request("POST", "/v1/chat/completions", canonical(job.body()).encode(),
                     {"Content-Type": "application/json"})
        reply = conn.getresponse()
        if reply.status != 200:
            raise RuntimeError(f"local inference failed, HTTP {reply.status}")
        result = parse(reply.read())
    finally:
        conn.close()
    choice = result["choices"][0]
    return job.record(choice["message"]["content"], choice["finish_reason"], result["usage"])


def identity(port, weights):
    """Bind a local llama-server run to the file the operator supplied."""
    conn = HTTPConnection("127.0.0.1", port, timeout=20)
    try:
        conn.request("GET", "/props")
        reply = conn.getresponse()
        if reply.status != 200:
            raise RuntimeError("llama-server is not ready")
        props = parse(reply.read())
    finally:
        conn.close()
    if (str(weights.resolve(strict=True)) != props["model_path"]
            or props["model_alias"] != "local-qwen"
            or props["default_generation_settings"]["n_ctx"] != 8192
            or props["total_slots"] != 1):
        raise ValueError("unexpected model path, alias, context size or slot count")
    digest = sha256()
    with weights.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return {"weights_sha256": digest.hexdigest(), "server": props["build_info"],
            "context": 8192, "alias": "local-qwen", "slots": 1}


def collect(jobs, port: int, out: Path, weights: Path):
    if out.exists():
        raise FileExistsError(out)
    folder = out.with_suffix(".partial")
    folder.mkdir(exist_ok=True, parents=True)
    source = identity(port, weights)
    lock = folder / "identity.json"
    if not lock.exists():
        if any(folder.iterdir()):
            raise ValueError("partial run has no model identity")
        save(lock, source)
    if parse(lock.read_bytes()) != source:
        raise ValueError("model changed since acquisition began")
    records = []
    for job in jobs:
        path = folder / (job.key + ".json")
        if path.exists():
            row = parse(path.read_bytes())
        else:
            row = query(job, port)
            save(path, row)
        records.append(row)
        check_records(jobs, records, partial=True)
        print(job.key, row["finish"], row["usage"].get("completion_tokens"), flush=True)
    check_records(jobs, records)
    if identity(port, weights) != source:
        raise ValueError("model changed during acquisition")
    save(out, records)
