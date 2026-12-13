"""Load versioned, content-addressed scenarios. External inputs are data only."""
from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
import re

from ..lab.catalog import hash_value
from ..lab.guest import parse
from ..lab.session import clean
from ..lab.spec import LAYERS
from .model import Probe, Scenario

VERSION = "upkeep-field-0.3.dev1"
POOLS = ("old", "upgraded", "switched", "protected")


def unpack(data):
    if not isinstance(data, dict) or set(data) != set(Scenario.__dataclass_fields__):
        raise ValueError("malformed scenario")
    return Scenario(**{**data, **{k: [Probe(**p) for p in data[k]] for k in POOLS}})


def inspect(s):
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", s.name):
        raise ValueError("invalid workflow name")
    if set(s.files) != set(LAYERS) or set(s.alternate) != {"memory.json", "bindings.json"}:
        raise ValueError("invalid installation")
    for key, text in [*s.files.items(), *s.alternate.items(), ("skill.py", s.fix)]:
        clean(key, text)
    if not all(isinstance(t, str) and t.strip() for t in (s.task, s.manual, s.change, s.plan)):
        raise ValueError("missing business evidence")
    names = set()
    for part in POOLS:
        pool = getattr(s, part)
        if len(pool) < (2 if part == "protected" else 4):
            raise ValueError(f"not enough requests in {part}")
        for probe in pool:
            if not isinstance(probe.request, dict) or not probe.name or probe.name in names:
                raise ValueError("invalid request or duplicate name")
            names.add(probe.name)
    return s


def load(seed: int, paths=()):
    if paths:
        panel = []
        for p in paths:
            path = Path(p)
            if path.suffix != ".json" or path.stat().st_size > 2_000_000:
                raise ValueError("expected a scenario JSON file of at most 2 MB")
            panel.append(unpack(parse(path.read_bytes())))
    else:
        from . import bikes, books, notebooks, reading
        panel = [source.build(seed) for source in (bikes, books, notebooks, reading)]
    if len({ep.name for ep in panel}) != len(panel):
        raise ValueError("duplicate workflows")
    return [inspect(s) for s in sorted(panel, key=lambda s: s.name)]


def manifest(panel):
    hashes = [hash_value(asdict(s)) for s in panel]
    return {"protocol": VERSION, "panel_sha256": hash_value([VERSION, hashes]),
            "cases": hashes, "families": len(panel), "trajectories": len(panel) * 4,
            "decisions": 10 * len(panel), "service_windows": 14 * len(panel),
            "distinct_probes": sum(len(getattr(s, p)) for s in panel for p in POOLS)}
