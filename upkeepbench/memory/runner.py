"""Fresh adapter invocations and resumable, loopback-only model collection."""

from __future__ import annotations

import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from ..incidents import study
from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from ..watch.collect import check_server, request, validate
from . import controllers, engine, protocol, score


def digest(path):
    result = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def _usage(content, elapsed, finish="stop", prompt=0, completion=0):
    return {
        "content": content,
        "finish": finish,
        "usage": {"elapsed_ms": elapsed, "prompt_tokens": prompt, "completion_tokens": completion},
    }


def wire(body):
    return {"instructions": protocol.GUIDE, "observation": body, "schema": protocol.allowed(body)}


class Client:
    """A trusted local Python adapter gets a fresh process and working directory per turn."""

    def __init__(self, path: Path):
        self.path = path.resolve(strict=True)

    def identity(self):
        return {"type": "client", "python_sha256": digest(self.path)}

    def __call__(self, _tag, _turn, body):
        start = perf_counter()
        with TemporaryDirectory(prefix="memory-client-") as cwd:
            result = subprocess.run(
                [sys.executable, "-IB", "-X", "utf8", str(self.path)],
                input=canonical(wire(body)).encode(),
                capture_output=True,
                cwd=cwd,
                timeout=240,
            )
        if result.returncode:
            raise RuntimeError("adapter did not exit normally")
        if len(result.stdout) > 8192:
            raise ValueError("adapter output exceeds 8 KiB")
        return _usage(result.stdout.decode("utf8"), round(1000 * (perf_counter() - start)))


class Local:
    """Log one file per call, even when the full request is identical across two sessions."""

    def __init__(self, port, weights, work, design):
        self.port, self.weights = port, weights.resolve(strict=True)
        self.meta = self.identity()
        self.path = work / hash_value([design, self.meta])

    def identity(self):
        return {
            "type": "local",
            "server": check_server(self.port, self.weights),
            "weights_sha256": digest(self.weights),
            "context": 8192,
            "slots": 1,
        }

    def __call__(self, tag, turn, body):
        message = protocol.request(body)
        key = hash_value(message)
        path = self.path / (f"{tag}-{turn}.json")
        if not path.exists():
            if check_server(self.port, self.weights) != self.meta["server"]:
                raise ValueError("model server changed")
            start = perf_counter()
            reply = request(self.port, message)
            elapsed = round(1000 * (perf_counter() - start))
            choice = reply["choices"][0]
            data = _usage(
                choice["message"]["content"],
                elapsed,
                choice["finish_reason"],
                reply["usage"]["prompt_tokens"],
                reply["usage"]["completion_tokens"],
            )
            validate(data, protocol.TOKEN_LIMIT)
            study.save(path, {"request": key, "record": data})
        logged = parse(path.read_bytes())
        if logged["request"] != key:
            raise ValueError("the resumed decision has different input")
        return logged["record"]


def run(rows, store, *, actor=None, recording=None, workers=1, progress=None):
    if type(workers) is not int or not 1 <= workers <= 8:
        raise ValueError("workers must be in 1..8")
    roots = engine.roots(rows)
    if recording is not None and (
        not isinstance(recording, dict) or set(recording) != {name for name, _, _ in roots}
    ):
        raise ValueError("missing or extra opening")

    def one(task):
        name, case, scope = task
        saved = recording[name] if recording is not None else None
        if recording is not None and not isinstance(saved, dict):
            raise ValueError("invalid response log")
        tape = engine.Tape(actor=actor, recording=saved)
        trace = engine.run_root(case, scope, store, tape)
        if progress:
            progress(name, len(tape.log), sum(map(len, tape.log.values())))
        return name, trace, tape.log

    with ThreadPoolExecutor(workers) as pool:
        batch = list(pool.map(one, roots))
    traces = {k: v for k, v, _ in batch}
    records = {k: v for k, _, v in batch}
    return traces, records, score.score(traces, records)


def control(policy, rows, store, workers=1):
    return run(rows, store, actor=controllers.scripted(policy), workers=workers)
