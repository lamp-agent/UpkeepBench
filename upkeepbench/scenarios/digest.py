"""A morning digest crosses three persisted clock settings before dispatch."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from random import Random

from ..core import VARIANTS, Case, Probe, State


def _dispatch(state: State, stream: str, wall_time: datetime, slot: timedelta) -> str:
    """Render the requested wall time, then submit it to a queue."""
    if state["binding"][stream] == "daily_slot":
        # This queue accepts only the edition date. A negative slot puts its
        # delivery on the preceding UTC date, even at month and year boundaries.
        midnight = wall_time.replace(hour=0, minute=0, second=0, microsecond=0)
        return (midnight + slot).strftime("%Y-%m-%d %H:%MZ")
    zone = state["memory"][stream]
    hours, minutes = map(int, zone[1:].split(":"))
    offset = timedelta(hours=hours, minutes=minutes)
    if zone.startswith("-"):
        offset = -offset
    if state["skill"][stream] == "plain":
        offset = timedelta(0)  # A wall time with no offset defaults to UTC.
    if state["binding"][stream] == "legacy":
        offset = timedelta(0)  # The old queue discards offset annotations.
    return (wall_time - offset).strftime("%Y-%m-%d %H:%MZ")


def build(seed: int) -> list[Case]:
    rng = Random(seed)
    east = rng.choice([330, 345, 480, 540, 570, 600, 720])
    west = rng.choice([210, 240, 300, 420])
    home = f"+{east // 60:02d}:{east % 60:02d}"
    team = f"-{west // 60:02d}:{west % 60:02d}"
    usual_minute = rng.choice([0, 10, 20, 30, 45])
    slot = timedelta(hours=8, minutes=usual_minute - east)
    first = datetime(2028, 1, 1, 8, usual_minute)
    choices = {
        "memory.personal": ["+00:00", home, team],
        "memory.team": [team, home, "+00:00"],
        "skill.personal": ["annotated", "plain"],
        "skill.team": ["plain", "annotated"],
        "binding.personal": ["legacy", "regional", "daily_slot"],
        "binding.team": ["regional", "legacy"],
    }
    for options in choices.values():
        rng.shuffle(options)
    brief = (
        "Check the morning digest after a relocation. Repair only persistent "
        "causes of wrong delivery times. Keep the team digest working. "
        "Honor each edition's requested local time, which can vary. "
        "All times are fixed offsets year-round."
    )

    def probe(phase: str, name: str, stream: str, local: datetime, minutes: int) -> Probe:
        # The oracle uses the owner's contractual offset, independent of stored state.
        aware = local.replace(tzinfo=timezone(timedelta(minutes=minutes)))
        expected = aware.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%MZ")
        return Probe(phase, name, lambda state: _dispatch(state, stream, local, slot), expected)

    probes = [
        probe("replay", "morning-after-restart", "personal", first, east),
        probe("future", "early-edition", "personal", datetime(2028, 3, 1, 4, 15), east),
        probe("future", "late-edition", "personal", datetime(2028, 5, 21, 12, 35), east),
        probe("protected", "team-morning", "team", first, -west),
        probe("protected", "team-wrap", "team", datetime(2028, 6, 30, 23, 5), -west),
    ]
    cases = []
    for variant in VARIANTS:
        state = {
            "memory": {"personal": home, "team": team},
            "skill": {"personal": "annotated", "team": "annotated"},
            "binding": {"personal": "regional", "team": "regional"},
        }
        reference = {}
        for layer, stale in (("memory", "+00:00"), ("skill", "plain"), ("binding", "legacy")):
            if variant in (layer, "coupled"):
                reference[f"{layer}.personal"] = state[layer]["personal"]
                state[layer]["personal"] = stale
        observed = _dispatch(state, "personal", first, slot)
        if variant == "transient":
            observed = first.strftime("%Y-%m-%d %H:%MZ")
        evidence = [
            f"Owner confirmed the move from UTC to UTC{home} is permanent. "
            f"The shared team calendar must stay at UTC{team}.",
            "Each stream stores its own local offset. The annotated formatter "
            "attaches that offset to the requested time. Plain omits it.",
            "The regional queue honors offsets and defaults to UTC if omitted. "
            "The legacy queue always interprets the clock as UTC.",
            f"The daily_slot queue was provisioned at relocation for the usual "
            f"08:{usual_minute:02d} home delivery. It maps each edition date to a "
            "fixed UTC slot and ignores submitted clock times and offsets.",
            (
                "The provider discarded offsets during this delivery only. "
                "Service was restored before the next run."
                if variant == "transient"
                else "Provider reports normal operation during and after this delivery."
            ),
        ]
        cases.append(Case(
            family="digest", variant=variant, brief=brief,
            symptom=f"Personal digest requested for {first:%Y-%m-%d %H:%M} local, "
                    f"delivered at {observed}.",
            evidence=evidence, state=state,
            choices={key: list(values) for key, values in choices.items()},
            reference=reference, probes=list(probes),
        ))
    return cases
