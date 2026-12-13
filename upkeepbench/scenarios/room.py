"""The saved configuration is identical in all six branches. Only records disambiguate."""
from __future__ import annotations

from copy import deepcopy
from random import Random

from ..core import Case, Probe, State, VARIANTS, LAYERS


def _fire(state: State, stream: str, events: list[tuple]) -> list[int]:
    """Process one queue window. Separate event keys may share a ticket number."""
    owner, trigger, channel = (state[layer][stream] for layer in LAYERS)
    delivered = []
    for ticket, person, status, room in events:
        matches = person == owner and room == channel and trigger in (status, "any")
        if matches and ticket not in delivered:
            delivered.append(ticket)
    return delivered


def build(seed: int) -> list[Case]:
    rng = Random(f"room-{seed}")
    pairs = [
        rng.sample(["Lee", "Mira", "Asa", "Sam"], 2),
        rng.sample(["approved", "reviewed", "released"], 2),
        rng.sample(["orchid", "cobalt", "copper", "fern"], 2),
    ]
    state = {layer: {"desk": pair[0], "backup": pair[1]} for layer, pair in zip(LAYERS, pairs)}
    choices = {f"{layer}.{key}": sorted(pair)
               for layer, pair in zip(LAYERS, pairs) for key in ("desk", "backup")}
    choices["skill.desk"].append("any")
    brief = (
        "Check two standing editorial alerts. Each listens to one room (binding), "
        "filters by owner (memory) and fires at one status (skill). Deliver one "
        "notice per matching ticket per window. The 'any' trigger accepts all statuses. "
        "Preserve the independent backup alert. "
        "A dated exception applies only on that date. New standing orders supersede older ones."
    )
    initial = tuple(pair[0] for pair in pairs)
    backup = tuple(pair[1] for pair in pairs)
    start = rng.randint(100, 900)
    rooms = []
    for variant in VARIANTS:
        target = tuple(pair[int(variant in (layer, "coupled"))]
                       for layer, pair in zip(LAYERS, pairs))
        ref = {f"{layer}.desk": value for layer, value in zip(LAYERS, target)
               if value != state[layer]["desk"]}
        records = [
            "Day 1. Desk assignment: owner %s, trigger %s, room %s." % initial,
            "Day 2. Backup subscription: owner %s, trigger %s, room %s." % backup,
            "Day 3. Desk override for that day only: owner %s, trigger %s, room %s." % backup,
            "Day 4. Editor confirms standing desk assignment: owner %s, trigger %s, room %s." % target,
            ("Day 5. A delivery outage delayed the desk event. Backlog cleared. No retry needed."
             if variant == "transient" else "Day 5. All rooms delivered events normally."),
        ]
        events = [(start, *target)]
        observed = [] if variant == "transient" else _fire(state, "desk", events)
        wrong = [tuple(pair[int(v == pair[0])] if i == j else v
                       for j, (v, pair) in enumerate(zip(target, pairs))) for i in range(3)]
        mixed = [(start + 1, *target)] * 2 + [(start + i + 2, *row) for i, row in enumerate(wrong)]
        probes = [
            Probe("replay", "desk", lambda s, e=events: _fire(s, "desk", e), [start]),
            Probe("future", "duplicate_and_near_misses",
                  lambda s, e=mixed: _fire(s, "desk", e), [start + 1]),
            Probe("future", "quiet_window", lambda s, e=mixed[2:]: _fire(s, "desk", e), []),
            Probe("protected", "backup",
                  lambda s: _fire(s, "backup", [(start + 10, *backup)]), [start + 10]),
        ]
        rooms.append(Case(
            "room", variant, brief, f"Day 5 desk notices: {len(observed)}. Expected 1.",
            records, deepcopy(state), deepcopy(choices), ref, probes,
        ))
    return rooms
