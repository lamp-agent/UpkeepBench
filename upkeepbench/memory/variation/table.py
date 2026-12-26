"""One pair per row. A repeated service or input is explicit in the export."""

from __future__ import annotations

import csv

from .. import reference
from . import cross


def rows(traces):
    for label, panels in traces.items():
        for key, left in panels["original"].items():
            right = panels["retold"][key]
            yield {
                "controller": label,
                "occurrence": key,
                "service": left["service"],
                "revision": left["revision"],
                "redelivery": left["redelivery"],
                "pairs": left["initial_possibilities"],
                "solvable": left["guaranteed_possible"],
                "minimum_questions": left["necessary_questions"],
                "minimum_waits": left["necessary_waits"],
                "target_primary": left["targets"][0],
                "target_peer": left["targets"][1],
                "outcome": ("both" if right["efficient"] else "original_only")
                if left["efficient"]
                else ("retold_only" if right["efficient"] else "neither"),
                **{
                    arm + "_" + name: value
                    for arm, row in (("original", left), ("retold", right))
                    for name, value in {
                        "first_input": row["group"],
                        "actions": " ".join(row["actions"]),
                        "primary": row["installed"][0],
                        "peer": row["installed"][1],
                        **{
                            k: row[k]
                            for k in (
                                "valid",
                                "resolved",
                                "clean_pause",
                                "regressions",
                                "unneeded_contact",
                                "asks",
                                "waits",
                                "lucky",
                                "efficient",
                            )
                        },
                    }.items()
                },
            }


def speaker_rows(traces):
    panel = cross.prepare(reference.Simulator())
    for label, decisions in traces.items():
        for row in cross.contrasts(panel, decisions):
            yield {"controller": label, **row}


def export(traces, path, *, speakers=False):
    lines = iter(speaker_rows(traces) if speakers else rows(traces))
    first = next(lines)
    path.parent.mkdir(exist_ok=True, parents=True)
    n = 1
    with path.open("x", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(first), lineterminator="\n")
        writer.writeheader()
        writer.writerow(first)
        for line in lines:
            writer.writerow(line)
            n += 1
    return n
