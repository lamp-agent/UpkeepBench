"""Compute deterministic delivery reports and verify them by execution."""

from __future__ import annotations

from collections import Counter
from hashlib import sha256
from pathlib import Path

from ..lab.catalog import hash_value
from ..lab.guest import canonical
from .policy import POLICIES, controller
from .scoring import sync_comparison
from .session import Session
from .worlds import CASES

SCHEMA = "upkeepbench.joint/1"


def protocol_digest():
    root = Path(__file__).resolve().parent.parent
    inputs = (
        "joint/files.py",
        "joint/worlds.py",
        "joint/policy.py",
        "joint/session.py",
        "joint/scoring.py",
        "joint/study.py",
        "skills/cards.py",
        "memory/reference.py",
        "memory/storage.py",
        "environment/service.py",
    )
    return hash_value(
        {
            name: sha256((root / name).read_text(encoding="utf8").encode("utf8")).hexdigest()
            for name in inputs
        }
    )


def _selection(cases):
    if cases is None:
        return list(CASES)
    if (
        not isinstance(cases, (tuple, list))
        or not cases
        or not all(c in CASES for c in cases)
        or len(set(cases)) != len(cases)
    ):
        raise ValueError("choose a nonempty list of distinct weekly histories")
    return [name for name in CASES if name in cases]


def run(actor=None, *, policy=None, cases=None, cold=False):
    if actor is None:
        policy = "selective" if policy is None else policy
        actor = controller(policy)
    elif policy is not None or not callable(actor):
        raise ValueError("use a callable or a named reporting policy")
    names = _selection(cases)
    digest = protocol_digest()
    episodes = []
    totals = Counter()
    for name in names:
        with Session(name, cold=cold) as session:
            while not session.done:
                session.apply(actor(session.observe()))
            episode = session.finish()
        episodes.append(episode)
        totals.update(episode["metrics"])
    if protocol_digest() != digest:
        raise RuntimeError("reporting protocol changed during collection")
    report = {
        "schema": SCHEMA,
        "protocol": digest,
        "policy": policy,
        "cold": cold,
        "cases": names,
        "episodes": episodes,
        "sync": sync_comparison(episodes),
        "summary": {"episodes": len(names), "passed": sum(ep["passed"] for ep in episodes), **totals},
    }
    report["record_digest"] = hash_value(report)
    return report


def inspect(report):
    """Check every action, new mailbox delivery and terminal state in a fresh installation."""
    if (
        not isinstance(report, dict)
        or report.get("schema") != SCHEMA
        or report.get("protocol") != protocol_digest()
        or report.get("record_digest")
        != hash_value({k: v for k, v in report.items() if k != "record_digest"})
    ):
        raise ValueError("unexpected weekly report or digest")
    try:
        names, policy, episodes = report["cases"], report["policy"], report["episodes"]
        if names != _selection(names) or names != [ep["case"] for ep in episodes]:
            raise ValueError("missing or reordered weekly histories")
        if policy is None:
            actions = iter(item["action"] for ep in episodes for item in ep["steps"])

            def replay(_):
                return next(actions)
        elif policy in POLICIES:
            replay = None
        else:
            raise ValueError("unknown policy")
        rerun = run(replay, policy=policy, cases=names, cold=report["cold"])
        if canonical(rerun) != canonical(report):
            raise ValueError("weekly report differs from replay")
    except (KeyError, TypeError, AttributeError, StopIteration, RecursionError, OverflowError) as exc:
        raise ValueError("invalid weekly report fields") from exc
    return rerun
