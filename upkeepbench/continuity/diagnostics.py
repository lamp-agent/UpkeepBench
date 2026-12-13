"""Post hoc checks for identical observations, wrong versions and broken services."""
from __future__ import annotations

from ..watch.study import read
from .protocol import SLOTS


def summarize(model, records):
    calls = {r["tag"]: r for r in records}
    duplicates = repeats = 0
    for row in model["rows"]:
        prefix = f"{row['family']}-{row['pair']}-"
        a = calls[prefix + str(row["side"]) + "-note"]
        b = calls[prefix + "0-erased"]
        if a["request"] == b["request"]:
            duplicates += 1
            repeats += all(a["record"][k] == b["record"][k] for k in ("finish", "content"))
    arms = {}
    for arm in model["arms"]:
        stages = {}
        for stage, source, dest, expected in (("now", "installed", "current", "target"),
                                               ("after", "mounted", "next", "future")):
            counts = {slot: dict(needed=0, repaired=0, intact=0, damaged=0, redundant=0) for slot in SLOTS}
            for r in model["rows"]:
                plan = r["arms"][arm]
                before = r[source] if stage == "now" else plan[source]
                for i, key in enumerate(SLOTS):
                    c = counts[key]
                    if before[i] == r[expected][i]:
                        c["intact"] += 1
                        c["damaged"] += plan[dest][i] != r[expected][i]
                    else:
                        c["needed"] += 1
                        c["repaired"] += plan[dest][i] == r[expected][i]
                    c["redundant"] += plan[stage][i] == before[i]
            totals = {k: sum(row[k] for row in counts.values()) for k in counts["skill"]}
            stages[stage] = dict(total=totals, slots=counts)
        arms[arm] = stages
    return dict(note_equals_erased=duplicates, same_reply=repeats, arms=arms)


def evaluate(root, result):
    return {label: summarize(result["models"][label], read(root / (label + ".json"))["rows"])
            for label in ("large", "granite")}
