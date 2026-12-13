"""Loopback model adapter with per-decision evidence and resumable collection."""
from __future__ import annotations

from hashlib import sha256
from http.client import HTTPConnection
from pathlib import Path
from time import perf_counter

from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from ..upgrade.collect import save
from .catalog import cases
from .protocol import trajectory, manifest
from .runtime import Runtime


def request(port, payload=None):
    conn = HTTPConnection("127.0.0.1", port, timeout=240)
    try:
        if payload is None:
            conn.request("GET", "/props")
        else:
            conn.request("POST", "/v1/chat/completions", canonical(payload).encode(),
                         {"Content-Type": "application/json"})
        reply = conn.getresponse()
        if reply.status != 200:
            raise RuntimeError(f"loopback server HTTP {reply.status}")
        return parse(reply.read())
    finally:
        conn.close()


def check_server(port, weights):
    props = request(port)
    if (weights.resolve(strict=True) != Path(props["model_path"])
            or props["model_alias"] != "watch-agent" or props["total_slots"] != 1
            or props["default_generation_settings"]["n_ctx"] != 8192):
        raise ValueError("unexpected server, model, slot count or context")
    return props["build_info"]


def identity(port, weights, seed):
    build = check_server(port, weights)
    digest = sha256()
    with weights.open("rb") as fp:
        for chunk in iter(lambda: fp.read(1024 * 1024), b""):
            digest.update(chunk)
    return dict(server=build, model=digest.hexdigest(), panel=hash_value(manifest(seed)),
                context=8192, slots=1, seed=seed)


def validate(record, limit=1024):
    if (not isinstance(record, dict) or set(record) != {"content", "finish", "usage"}
            or not isinstance(record["finish"], str)
            or record["content"] is not None and not isinstance(record["content"], str)
            or not isinstance(record["usage"], dict)):
        raise ValueError("malformed record")
    usage = record["usage"]
    for key in ("prompt_tokens", "completion_tokens", "elapsed_ms"):
        if type(usage.get(key)) is not int or usage[key] < 0:
            raise ValueError("malformed usage")
    if usage["completion_tokens"] > limit:
        raise ValueError("over budget")


def collect(port, weights, cache, out, *, seed=307):
    if out.exists():
        raise FileExistsError(out)
    folder = out.with_suffix(".partial")
    folder.mkdir(parents=True, exist_ok=True)
    meta = identity(port, weights, seed)
    mark = folder / "identity.json"
    if not mark.exists():
        if any(folder.iterdir()):
            raise ValueError("existing records without provenance")
        save(mark, meta)
    if parse(mark.read_bytes()) != meta:
        raise ValueError("source changed")
    runtime, logs = Runtime(cache), {}
    for _, scenario in cases(seed):
        def actor(key, body):
            file = folder / f"{scenario.name}-{key}.json"
            digest = hash_value(body)
            if not file.exists():
                if check_server(port, weights) != meta["server"]:
                    raise ValueError("server build changed")
                start = perf_counter()
                reply = request(port, body)
                elapsed = round(1000 * (perf_counter() - start))
                choice = reply["choices"][0]
                usage = {k: reply["usage"][k] for k in ("prompt_tokens", "completion_tokens")}
                record = dict(content=choice["message"]["content"], finish=choice["finish_reason"],
                              usage={**usage, "elapsed_ms": elapsed})
                save(file, dict(request=digest, record=record))
            row = parse(file.read_bytes())
            if row["request"] != digest:
                raise ValueError(f"changed observation {scenario.name} {key}")
            validate(row["record"])
            return row["record"]

        _, logs[scenario.name], _ = trajectory(scenario, actor, runtime)
        print(scenario.name, len(logs[scenario.name]), "decisions", flush=True)
    if identity(port, weights, seed) != meta:
        raise RuntimeError("source changed during study")
    save(out, dict(identity=meta, logs=logs))
