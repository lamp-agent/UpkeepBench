"""Acquire unedited replies from a loopback server. Each call gets a fresh conversation."""
from __future__ import annotations

from time import perf_counter

from ..lab.catalog import hash_value
from ..upgrade.collect import save
from ..watch.collect import identity, request, check_server, validate
from ..watch.study import read, validate_design
from .formatting import experiment, FORMAT


class Server:
    def __init__(self, weights, port, out, spec):
        if out.exists():
            raise FileExistsError(out)
        self.weights, self.port, self.out = weights, port, out
        self.root = out.with_suffix(".partial")
        self.root.mkdir(parents=True, exist_ok=True)
        self.meta = identity(port, weights, 307)
        self.spec = hash_value(spec)
        mark = self.root / "identity.json"
        expected = dict(meta=self.meta, spec=self.spec)
        if not mark.exists():
            if any(self.root.iterdir()):
                raise ValueError("missing collection identity")
            save(mark, expected)
        if read(mark) != expected:
            raise ValueError("collection identity changed")

    def call(self, tag, body):
        destination = self.root / (tag + ".json")
        digest = hash_value(body)
        if not destination.exists():
            if self.meta["server"] != check_server(self.port, self.weights):
                raise ValueError("inference server changed")
            start = perf_counter()
            answer = request(self.port, body)
            elapsed = round(1000 * (perf_counter() - start))
            choice = answer["choices"][0]
            usage = {k: answer["usage"][k] for k in ("prompt_tokens", "completion_tokens")}
            rec = dict(content=choice["message"]["content"], finish=choice["finish_reason"],
                       usage={**usage, "elapsed_ms": elapsed})
            save(destination, dict(digest=digest, record=rec))
        row = read(destination)
        if digest != row["digest"]:
            raise ValueError("different request at " + tag)
        validate(row["record"])
        return row["record"]

    def finish(self, **data):
        if identity(self.port, self.weights, 307) != self.meta:
            raise ValueError("inference identity changed")
        save(self.out, dict(identity=self.meta, specification=self.spec, **data))


def collect_format(study, label, server):
    if (server.meta["model"] != validate_design(study)[label]
            or server.meta["server"] != read(study / (label + ".json"))["identity"]["server"]):
        raise ValueError("matched study requires the original weights and server build")

    def respond(family, key, arm, payload):
        if key == "start" and arm == "json":
            print(family, flush=True)
        return server.call(f"{family}-{key}-{arm}", payload)

    data = experiment(study, label, respond)
    server.finish(label=label, schema=hash_value(FORMAT), rows=data)
