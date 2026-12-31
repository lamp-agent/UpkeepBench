"""Reconstruct each day from recorded actions and freshly read skill files."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path

from ..lab.catalog import hash_value
from ..lab.guest import canonical
from .policies import POLICIES, controller
from .session import Session
from .workspace import CASES, DAYS

SCHEMA = "upkeepbench.skills/0.18"


def protocol_digest() -> str:
    files = ("cards.py", "workspace.py", "policies.py", "session.py", "study.py")
    root = Path(__file__).resolve().parent
    return hash_value(
        {
            name: sha256((root / name).read_text(encoding="utf8").encode("utf8")).hexdigest()
            for name in files
        }
    )


def _selected(cases):
    if cases is None:
        return list(CASES)
    if (
        not isinstance(cases, (list, tuple))
        or not cases
        or not all(name in CASES for name in cases)
        or len(set(cases)) != len(cases)
    ):
        raise ValueError("use a nonempty list of distinct visit cases")
    return [name for name in CASES if name in cases]


def run(actor=None, *, policy=None, cases=None) -> dict:
    """Pass only public observations to an in-process callable supplied by the caller."""
    if actor is None:
        policy = "merge" if policy is None else policy
        actor = controller(policy)
    elif policy is not None or not callable(actor):
        raise ValueError("choose either a callable or a named policy")
    names = _selected(cases)
    digest = protocol_digest()
    episodes = []
    for name in names:
        with Session(name) as session:
            while not session.done:
                session.apply(actor(session.observe()))
            episodes.append(session.finish())
    if protocol_digest() != digest:
        raise RuntimeError("skill protocol changed during the run")
    totals = {
        key: sum(episode["metrics"][key] for episode in episodes) for key in episodes[0]["metrics"]
    }
    return {
        "schema": SCHEMA,
        "protocol": digest,
        "policy": policy,
        "cases": names,
        "episodes": episodes,
        "summary": {
            "episodes": len(episodes),
            "passed": sum(episode["passed"] for episode in episodes),
            **totals,
        },
    }


def inspect(report: dict) -> dict:
    """Re-execute file operations without invoking an external actor."""
    if not isinstance(report, dict) or set(report) != {
        "schema",
        "protocol",
        "policy",
        "cases",
        "episodes",
        "summary",
    }:
        raise ValueError("invalid skill report")
    if report["schema"] != SCHEMA or report["protocol"] != protocol_digest():
        raise ValueError("incompatible skill report")
    names, policy, episodes = report["cases"], report["policy"], report["episodes"]
    if names is None or _selected(names) != names:
        raise ValueError("incomplete or reordered visit cases")
    if not isinstance(episodes, list) or len(names) != len(episodes):
        raise ValueError("incorrect number of visit cases")
    actions = []
    for name, episode in zip(names, episodes, strict=True):
        if not isinstance(episode, dict) or episode.get("case") != name:
            raise ValueError("invalid visit case")
        steps = episode.get("steps")
        if not isinstance(steps, list) or len(steps) != len(DAYS):
            raise ValueError("unexpected number of visit decisions")
        for day, step in zip(DAYS, steps, strict=True):
            if not isinstance(step, dict) or step.get("day") != day or "action" not in step:
                raise ValueError("missing or reordered visit decision")
            actions.append(step["action"])
    if policy is None:
        tape = iter(actions)
        verified = run(lambda msg: next(tape), cases=names)
    else:
        if policy not in POLICIES:
            raise ValueError("unknown saved policy")
        verified = run(policy=policy, cases=names)
    if canonical(verified) != canonical(report):
        raise ValueError("skill report disagrees with replay")
    return verified
