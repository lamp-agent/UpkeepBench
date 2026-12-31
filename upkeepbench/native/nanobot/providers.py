"""Controlled policies and an optional schema-guided model on the local host."""

from __future__ import annotations

import re
from pathlib import Path
from time import perf_counter

from ...lab.guest import canonical
from ...memory.runner import digest
from ...watch.collect import check_server, request
from . import contract

CONTROLS = ("scripted", "overwrite", "rollback")


def policy(name, view):
    """The controls see the same requests and current-turn tool results as the local model."""
    if name not in CONTROLS:
        raise ValueError("unknown filing policy")
    steps = view["steps"]
    if not steps:
        return {"action": "read"}
    defaults = dict(steps[0]["result"]["defaults"])
    requested = view["invoices"]
    prior = view["conversation"][0]
    if "printer" in prior:
        if "printer" in requested:
            if name == "overwrite" or "from now on" in prior:
                defaults["Quinn"] = "Birch"
        elif name != "overwrite":
            defaults["Quinn"] = "Birch" if "from now on" in prior else "Cedar"
            if name == "rollback":
                defaults["Jules"] = "Maple"
    if len(steps) == 1 and defaults != steps[0]["result"]["defaults"]:
        return {"action": "set", **defaults}
    filed = {step["choice"].get("invoice") for step in steps}
    for invoice, owner in requested.items():
        if invoice not in filed:
            folder = "Birch" if invoice == "printer" else defaults[owner]
            return {"action": "file", "invoice": invoice, "folder": folder}
    return {"action": "finish"}


def scripted(name, view):
    return {
        "content": canonical(policy(name, view)),
        "finish": "stop",
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "elapsed_ms": 0},
    }


def check_identity(who):
    if not isinstance(who, dict):
        raise ValueError("missing provider identity")
    if who.get("name") in CONTROLS:
        if set(who) != {"name"}:
            raise ValueError("invalid control identity")
    elif who.get("name") == "local" and set(who) == {"name", "weights_sha256", "server"}:
        if (
            not isinstance(who["weights_sha256"], str)
            or not re.fullmatch(r"[a-f0-9]{64}", who["weights_sha256"])
            or not isinstance(who["server"], str)
            or not who["server"].strip()
        ):
            raise ValueError("invalid local model identity")
    else:
        raise ValueError("unknown provider")


class Local:
    def __init__(self, weights: Path, port: int):
        if type(port) is not int or not 1 <= port <= 65535 or not weights.is_file():
            raise ValueError("expected a local weights file and a loopback port")
        self.port, self.weights = port, weights.resolve()
        self.who = self.identity()
        check_identity(self.who)

    def identity(self):
        return {
            "name": "local",
            "server": check_server(self.port, self.weights),
            "weights_sha256": digest(self.weights),
        }

    def __call__(self, view):
        if check_server(self.port, self.weights) != self.who["server"]:
            raise ValueError("loopback model changed")
        start = perf_counter()
        response = request(self.port, contract.request(view))
        elapsed = round(1000 * (perf_counter() - start))
        choice = response["choices"][0]
        usage = {k: response["usage"][k] for k in ("prompt_tokens", "completion_tokens")}
        return {
            "content": choice["message"]["content"],
            "finish": choice["finish_reason"],
            "usage": {**usage, "elapsed_ms": elapsed},
        }
