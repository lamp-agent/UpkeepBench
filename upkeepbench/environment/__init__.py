"""Test recurring deliveries across a service restart, storage migration and partial sync."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from ..lab.catalog import hash_value
from ..lab.guest import canonical
from .controls import POLICIES, controller
from .evidence import CASES, LEDGER, verify_upstream
from .session import Session

__all__ = [
    "CASES",
    "POLICIES",
    "Session",
    "controller",
    "protocol_digest",
    "run",
    "inspect",
    "verify_upstream",
]

SCHEMA = "upkeepbench.environment/1"


def protocol_digest():
    root = Path(__file__).parent
    modules = ("evidence", "service", "scoring", "controls", "session", "__init__")
    return hash_value(
        {
            "schema": SCHEMA,
            "ledger": LEDGER,
            "sources": {name: (root / (name + ".py")).read_text(encoding="utf8") for name in modules},
        }
    )


def _summary(episodes):
    totals = Counter()
    for item in episodes:
        totals.update({key: int(value) for key, value in item["metrics"].items()})
    return {
        "cases": len(episodes),
        "passes": sum(ep["passed"] for ep in episodes),
        "totals": dict(totals),
    }


def run(actor=None, *, policy=None, cases=None, cold=True):
    """Run a trusted callable or a named control. The actor receives no case ID or future inputs."""
    if actor is None:
        policy = "selective" if policy is None else policy
        actor = controller(policy)
    elif policy is not None or not callable(actor):
        raise ValueError("pass one callable or one policy name")
    if cases is not None and not isinstance(cases, (tuple, list)):
        raise ValueError("supply a list of case names")
    selected = list(CASES if cases is None else cases)
    if (
        not selected
        or not all(type(item) is str and item in CASES for item in selected)
        or len(set(selected)) != len(selected)
    ):
        raise ValueError("expected distinct known cases")
    version = protocol_digest()
    episodes = []
    for name in selected:
        with Session(name, cold=cold) as s:
            while not s.done:
                s.apply(actor(s.observe()))
            episodes.append(s.finish())
    if version != protocol_digest():
        raise ValueError("environment protocol changed during the run")
    report = {
        "schema": SCHEMA,
        "protocol": version,
        "policy": policy,
        "cold": cold,
        "cases": selected,
        "episodes": episodes,
        "summary": _summary(episodes),
    }
    report["record_digest"] = hash_value(report)
    return report


def inspect(report):
    """Recreate all files and deliveries. Replay recorded external decisions without calling the actor."""
    if (
        type(report) is not dict
        or report.get("schema") != SCHEMA
        or report.get("protocol") != protocol_digest()
    ):
        raise ValueError("unsupported environment report")
    try:
        name = report["policy"]
        if name is None:
            actions = iter(step["action"] for ep in report["episodes"] for step in ep["steps"])

            def replay(_):
                return next(actions)
        else:
            replay = None
        fresh = run(replay, policy=name, cases=report["cases"], cold=report["cold"])
        if canonical(fresh) != canonical(report):
            raise ValueError("environment report disagrees with replay")
    except (TypeError, KeyError, StopIteration, AttributeError, RecursionError, OverflowError) as exc:
        raise ValueError("malformed environment report") from exc
    return fresh
