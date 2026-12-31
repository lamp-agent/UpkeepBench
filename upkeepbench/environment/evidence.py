"""Small projection of eight archived records. Verify against their full ledger on demand."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from pathlib import Path

from ..lab.guest import canonical

LEDGER = "b788d86cf672eabe887a941c532e2466e5fba4bbaef53c32908611612e79c609"
START = 1_700_000_000_000
INITIAL_INTERVAL = 120_000
PEER_INTERVAL = 600_000
ACTIVE = "sessions/active.jsonl"
DELETED = "sessions/deleted.jsonl"
NEXT = "sessions/new.jsonl"

# Times relative to START, in ms. Only the columns used by the application are retained.
# (restart, requested interval, persisted interval, next deadline, peer deadline)
TIMERS = {
    "recover/before": (90_000, 120_000, 120_000, 210_000, 600_000),
    "recover/after": (90_000, 120_000, 120_000, 120_000, 600_000),
    "steady/after": (90_000, 60_000, 60_000, 150_000, 600_000),
    "overdue/after": (140_000, 120_000, 120_000, 260_000, 600_000),
}
# (startup sync admitted, live paths, cached hashes, changed paths)
PLANS = {
    "deleted/before": (False, [ACTIVE], ["active-v1", "deleted-v1"], []),
    "deleted/after": (True, [ACTIVE], ["active-v1", "deleted-v1"], []),
    "edited/after": (True, [ACTIVE], ["active-v1"], [ACTIVE]),
    "unchanged/after": (False, [ACTIVE], ["active-v1"], []),
}


def verify_upstream(root=Path("studies/incidents-v0.12")) -> int:
    """Check the original archive and every consumed value, even when installed from a wheel."""
    from ..incidents.study import load

    items, _, record, result = load(Path(root))
    if result["ledger"] != LEDGER:
        raise ValueError("unexpected incident ledger")
    rows = {
        (r["incident"], r["condition"] + "/" + r["side"]): r["observed"] for r in record["observations"]
    }
    inputs = {c["id"]: c["input"] for c in items["nano-restart"].cases}
    for key, expected in TIMERS.items():
        raw = inputs[key.split("/")[0]]
        event = rows["nano-restart", key]
        timer = (
            raw["restarted_ms"] - START,
            raw["restart_interval_ms"],
            event["interval_ms"],
            event["due_ms"] - START,
            event["peer_due_ms"] - START,
        )
        if (
            raw["started_ms"] != START
            or raw["initial_interval_ms"] != INITIAL_INTERVAL
            or raw["peer_interval_ms"] != PEER_INTERVAL
            or event["enabled"] is not True
            or event["job_count"] != 2
            or canonical(timer) != canonical(expected)
        ):
            raise ValueError(f"deadline evidence changed for {key}")
    for key, expected in PLANS.items():
        event = rows["claw-session-sync", key]
        plan = (
            event["sync_allowed"],
            event["active_paths"],
            event["cached_hashes"],
            event["changed_paths"],
        )
        if event["reindex_all"] is not False or canonical(plan) != canonical(expected):
            raise ValueError(f"index evidence changed for {key}")
    return len(TIMERS) + len(PLANS)


@dataclass(frozen=True)
class Case:
    timer: str
    plan: str
    rewind: bool
    offline: bool = False


# Paired component changes and a later sync. The last three pairs are distinct controls.
PANEL = {
    f"timer-{clock}_index-{index}_{tag}": Case(f"recover/{clock}", f"deleted/{index}", rewind)
    for clock, index in product(("before", "after"), repeat=2)
    for tag, rewind in (("intact", False), ("rewind", True))
}
PANEL.update(
    {
        f"{name}_{tag}": Case(timer, plan, rewind, offline)
        for name, timer, plan, offline in (
            ("new-rate", "steady/after", "edited/after", False),
            ("expired", "overdue/after", "unchanged/after", False),
            ("unmounted", "recover/after", "unchanged/after", True),
        )
        for tag, rewind in (("intact", False), ("rewind", True))
    }
)
CASES = tuple(PANEL)
