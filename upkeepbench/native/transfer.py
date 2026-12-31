"""Validate one set of invoice decisions across four real execution paths."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from .agents_sdk import study as sdk
from .hermes import study as hermes
from .nanobot import study as nano
from .nanobot.providers import CONTROLS
from .openclaw import study as claw

RUNNERS = {"nanobot": nano, "agents_sdk": sdk, "openclaw": claw, "hermes": hermes}
INFERENCE = ("prompt_tokens", "completion_tokens", "elapsed_ms")


def _same(a, b, reason):
    if canonical(a) != canonical(b):
        raise ValueError(reason)


def _align(docs):
    """Join observations after each runner's own verifier has checked local evidence."""
    original = docs["nanobot"]
    trace = hash_value(original)
    who = original["provider"]
    work = original["turns"]
    metrics = {k: v for k, v in original["counts"].items() if k not in INFERENCE}
    for name in ("agents_sdk", "openclaw"):
        current = docs[name]
        _same(current["source_digest"], trace, f"different {name} decision source")
        _same(current["counts"], metrics, f"different {name} outcomes")
        if who["name"] == "local":
            _same(current["source"], original, f"different {name} provider trace")
    agent = docs["hermes"]
    _same(agent["provider"], who, "different Hermes provider")
    if who["name"] == "local":
        _same(agent["replay"]["sha256"], trace, "different Hermes decision source")
    _same(agent["turns"], work, "Hermes tool or file discrepancy")
    _same(agent["counts"], original["counts"], "different Hermes outcomes")
    for name, doc in docs.items():
        _same(original["paths"], doc["paths"], f"different {name} path results")
        if name != "nanobot" and set(doc["observations"]) != set(work):
            raise ValueError(f"incomplete {name} observations")

    for turn, row in work.items():
        files = row["files"]
        _same(
            docs["agents_sdk"]["observations"][turn]["files"],
            files,
            f"SDK output on {turn}",
        )
        _same(
            agent["observations"][turn]["files_sha256"],
            hash_value(files),
            f"Hermes output on {turn}",
        )
        obs = docs["openclaw"]["observations"][turn]
        _same(obs["files_digest"], hash_value(files), f"OpenClaw output on {turn}")
        _same(
            obs["tools_digest"],
            hash_value(row["tools"]),
            f"OpenClaw tool record on {turn}",
        )
        _same(
            obs["requests"],
            [c["request"] for c in row["calls"]],
            f"OpenClaw input on {turn}",
        )

    return {
        "provider": who,
        "source_digest": trace,
        "runner_evidence": {name: hash_value(doc) for name, doc in docs.items()},
        "stops": dict(Counter(row["stop"] for row in work.values())),
        "usage_once": {k: original["counts"][k] for k in INFERENCE},
        "counts": metrics,
        "paths": {k: row["passed"] for k, row in original["paths"].items()},
    }


def inspect(docs):
    if not isinstance(docs, dict) or set(docs) != set(RUNNERS):
        raise ValueError("expected a complete set of four runner reports")
    for name, module in RUNNERS.items():
        module.inspect(docs[name])
    return _align(docs)


def controls():
    """Load the packaged controls and compare their normalized business evidence."""
    bundled = {name: module.review() for name, module in RUNNERS.items()}
    return {name: _align({k: v[name] for k, v in bundled.items()}) for name in CONTROLS}


def read(folder: Path):
    docs = {k: parse((folder / f"{k}.json").read_bytes()) for k in RUNNERS}
    return inspect(docs)
