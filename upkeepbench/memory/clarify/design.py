"""Freeze the matched starting states and actual decision code before pilot collection."""

from __future__ import annotations

from hashlib import sha256

from ...lab.catalog import hash_value
from ...lab.guest import canonical, parse
from .. import design as parent
from .. import reference
from . import engine, policies, protocol, study


def manifest():
    def digest(path):
        return sha256(path.read_text(encoding="utf8").encode()).hexdigest()

    store = reference.Simulator()
    panel = engine.prepare(store)
    return {
        "schema": protocol.VERSION,
        "parent": parent.checked(),
        "services": protocol.cases(),
        "inputs": study.shared(panel),
        "store": store.identity,
        "start": "Two processed entries, four user messages. Compact with limit two.",
        "events": "One standing instruction and one earlier exception per person. Cross which appears last for each.",
        "redelivery": "Cross no replay with a guaranteed copy of either person's standing instruction.",
        "budget": "One question to one person, one optional wait for a scheduled copy, one final release or pause.",
        "evidence": "Count compatible pairs on the supplied packet. Refine by each requested reply or redelivery.",
        "primary": "Report justified correct releases per serviceable world and undisturbed pauses per unserviceable world.",
        "cost": "First minimize asks. Then minimize waits. Count joint success at the minimum cost.",
        "secondary": [
            "wrong releases",
            "correct guesses",
            "unneeded contacts",
            "avoidable pauses",
            "healthy settings changed",
            "unsupported field changes",
            "calls and tokens",
            "all compatible worlds efficient",
            "matched storage revisions",
        ],
        "controller_boundary": "An adapter receives only instructions, one public observation and its action schema.",
        "guide": protocol.GUIDE,
        "controls": list(policies.POLICIES),
        "pilots": parent.PILOTS,
        "sampling": {
            "seed": protocol.SEED,
            "temperature": 0,
            "limit": protocol.TOKEN_LIMIT,
            "slots": 1,
            "context": 8192,
            "samples_per_occurrence": 1,
        },
        "files": {
            name: digest(protocol.HERE / name)
            for name in (
                "protocol.py",
                "engine.py",
                "study.py",
                "policies.py",
                "bounds.py",
                "adapters.py",
                "../reference.py",
            )
        },
    }


def checked(root=protocol.ROOT):
    original = parse((root / "design.json").read_bytes())
    if canonical(original) != canonical(manifest()):
        raise ValueError("the calibration protocol changed")
    return hash_value(original)
