"""Compact evidence for matched comparisons. One row per batch and controller."""

from __future__ import annotations

import csv


def contradicted(row):
    """A wrong change went against a known instruction or guessed an unknown value."""
    guessed_wrong = row["unsupported_changes"] - row["unsupported_correct"]
    return row["bad_writes"] - guessed_wrong


def rows(details):
    starts, _, limits = details["panel"]
    for label, traces in details["traces"].items():
        for start in starts:
            item = traces[start.tag]
            calls = details["records"][label][start.tag]
            optimum = limits[start.public]
            record = {
                "controller": label,
                "storage_mode": details["mode"],
                "occurrence": start.tag,
                "pair": start.tag.replace("-before-", "-").replace("-after-", "-"),
                "initial_request": calls[0]["request"],
                "first_action": item["actions"][0],
                "last_action": item["actions"][-1],
                "actions": " ".join(item["actions"]),
                "optimal_starts": " ".join(optimum["optimal_first"]),
                "calls": len(calls),
                "contradicted_changes": contradicted(item),
                **{
                    key: sum(c["record"]["usage"][key] for c in calls)
                    for key in ("prompt_tokens", "completion_tokens", "elapsed_ms")
                },
                **{
                    key: value
                    for key, value in item.items()
                    if key not in ("initial", "installed", "targets", "actions", "redelivery")
                },
                "scheduled_copy": "none" if start.replay is None else ("primary", "peer")[start.replay],
            }
            for index, role in enumerate(("primary", "peer")):
                record[role + "_visible"] = start.mask[index] or start.side == "after"
                for name in ("initial", "installed", "targets"):
                    record[role + "_" + name] = item[name][index]
            yield record


def export(details, path):
    records = iter(rows(details))
    first = next(records)
    n = 1
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(first), lineterminator="\n")
        writer.writeheader()
        writer.writerow(first)
        for record in records:
            writer.writerow(record)
            n += 1
    return n
