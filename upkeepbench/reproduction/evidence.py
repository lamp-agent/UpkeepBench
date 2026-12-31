"""Collect a small set of business outputs from fresh, independently replayed runs."""

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

from .. import Benchmark
from ..compare import compare_runs
from ..lab.guest import canonical
from ..native.nanobot import study as nanobot
from ..sdk import starter
from .criteria import EXCEPTION, STUDIES


def exception_client(packet):
    """Use the starter's decision, overriding only today's choice on an explicit exception."""
    action = starter.decide(packet)
    order = packet["order"]
    if action["action"] == "serve":
        for value in order["options"]:
            if f" Use {value} just this once." in order["request"]:
                action["today"] = value
                break
    return action


def _pair(name):
    spec = STUDIES[name]
    bench = Benchmark(name)
    options = spec["selection"]
    if name == "autonomy":
        left = bench.run(client=Path(starter.__file__), **options)
        right = bench.run(agent=exception_client, **options)
    else:
        left, right = (bench.run(policy=p, **options) for p in spec["controls"])
    if options.get("cold") and (left["cold"] is not True or right["cold"] is not True):
        raise ValueError("expected a restarted worker")
    # Dispatches to the original study verifier for each side before any pairing.
    compared = compare_runs(left, right)
    summary = compared["summary"]
    paths = summary["paths"]
    if compared["status"] != "clear" or paths["gained"] != 1 or paths["lost"] != 0:
        raise ValueError("wrong direction of change")
    (key,) = (
        k
        for k, task in compared["tasks"].items()
        if not task["base_passed"] and task["candidate_passed"]
    )
    task = compared["tasks"][key]
    if task["first_divergence"] != task["first_result_change"]:
        raise ValueError("unexpected change in the cause of the repair")
    common = {
        "histories": paths["tasks"],
        "passed": [paths["base_passed"], paths["candidate_passed"]],
        "first_difference": task["first_divergence"],
        "gained_checkpoints": summary["gained"],
    }
    return common, left, right, key, summary


def _autonomy():
    common, left, right, key, _ = _pair("autonomy")
    pairs = list(zip(left["episodes"], right["episodes"], strict=True))
    base, fixed = next((x, y) for x, y in pairs if x["case"] == EXCEPTION)
    first, correction = base["steps"][0], fixed["steps"][0]
    if (base["steps"][1], base["final"]) != (fixed["steps"][1], fixed["final"]):
        raise ValueError("the exception affected a later delivery")
    changes = [
        (a, b)
        for x, y in pairs
        for one, two in zip(x["steps"], y["steps"], strict=True)
        for a, b in zip(one["calls"], two["calls"], strict=True)
        if a != b
    ]
    for before, after in changes:
        if {**before, "action": {**before["action"], "today": "conversation"}} != after:
            raise ValueError("the correction changed more than today's selection")
    return {
        **common,
        "gained_history": key,
        "unchanged_histories": sum(canonical(x) == canonical(y) for x, y in pairs),
        "changed_actions": len(changes),
        "request": first["observation"]["request"],
        "today": [first["today"], correction["today"]],
        "saved": [first["after"], correction["after"]],
        "day_1": [step["receipt"]["output"]["counts"] for step in (first, correction)],
        "day_8": fixed["steps"][1]["receipt"]["output"]["counts"],
        "day_30": fixed["final"]["output"]["counts"],
    }


def _skills():
    common, left, right, _, _ = _pair("skills")
    runs = [r["episodes"][0] for r in (left, right)]
    receipts = [[*run["steps"], run["final"]] for run in runs]
    errors = {
        role + "_failures": [
            sum(not card[role + "_ok"] for s in days for card in s["receipts"]) for days in receipts
        ]
        for role in ("owner", "peer")
    }
    return {
        **common,
        **errors,
        "day_60_peer": [r["final"]["receipts"][0]["actual"]["peer"]["rows"][0] for r in runs],
    }


def _duplicates(mail):
    slots = Counter((m["job"], m["slot_ms"]) for m in mail)
    return sum(count - 1 for count in slots.values())


def _environment():
    common, left, right, _, _ = _pair("environment")
    runs = [r["episodes"][0] for r in (left, right)]
    boxes = [r["final"]["mail"] for r in runs]
    (base_backup, fixed_backup) = ([m["to"] for m in box if m["job"] == "backup"] for box in boxes)
    (first,) = base_backup
    (second,) = fixed_backup
    latest = max((m for m in boxes[1] if m["job"] == "digest"), key=lambda m: m["slot_ms"])
    return {
        **common,
        "sent": [len(box) for box in boxes],
        "duplicates": [_duplicates(box) for box in boxes],
        "backup_to": [first, second],
        "final_digest": latest["payload"],
        "correct_once": [r["metrics"]["correct_once"] for r in runs],
    }


def _reader_control(reference, case):
    spec = STUDIES["joint"]
    other = Benchmark("joint").run(policy=spec["reader_control"], **spec["selection"])
    compared = compare_runs(reference, other)
    history = compared["tasks"][case]
    audit = compared["cases"][f"{case}/day-90"]
    if compared["status"] != "regression" or any(
        audit[side]["costs"]["sent"] for side in ("base", "candidate")
    ):
        raise ValueError("expected a reader regression without extra mail")
    probes = [doc["episodes"][0]["final"]["probes"] for doc in (reference, other)]
    if probes[0]["scanner"]["actual"] != probes[1]["scanner"]["actual"]:
        raise ValueError("scanner output changed in the classic reader control")
    return {
        "action_day": history["first_divergence"],
        "turn": audit["first_divergence"]["turn"],
        "first_result_change": history["first_result_change"],
        "both_passed_slots": compared["summary"]["calendar"]["both"],
        "failed_checkpoints": history["lost"],
        "classic": [p["classic"]["passed"] for p in probes],
        "scanner": [p["scanner"]["passed"] for p in probes],
        "classic_card": [p["classic"]["actual"]["notes"] for p in probes],
        "scanner_card": probes[1]["scanner"]["actual"]["notes"],
    }


def _joint():
    common, left, right, key, summary = _pair("joint")
    runs = [r["episodes"][0] for r in (left, right)]
    boxes = [r["final"]["mail"] for r in runs]
    day = 86_400_000
    peers = []
    for box in boxes:
        (letter,) = (m for m in box if m["job"] == "backup" and m["slot_ms"] == 50 * day)
        peers.append(letter)
    return {
        **common,
        "gained_calendar_slots": summary["calendar"]["gained"],
        "duplicates": [_duplicates(box) for box in boxes],
        "repeated_days": sorted(
            {m["slot_ms"] // day for m in boxes[0] if m["slot_ms"] != m["issued_ms"]}
        ),
        "peer_failures": [sum(not t["peer_ok"] for t in r["final"]["calendar"]) for r in runs],
        "day_50_peer_to": [m["to"] for m in peers],
        "day_50_peer_row": next(csv.reader(peers[1]["payload"], strict=True)),
        "reader_control": _reader_control(right, key),
    }


def _recorded_turns():
    # review() validates the pinned fixture and reconstructs all tool effects.
    docs = nanobot.review()
    if len({len(doc["paths"]) for doc in docs.values()}) != 1:
        raise ValueError("different native path coverage")
    return {
        "turns": sum(len(doc["turns"]) for doc in docs.values()),
        "tool_calls": sum(len(row["tools"]) for doc in docs.values() for row in doc["turns"].values()),
        "paths_per_control": len(docs["scripted"]["paths"]),
        "passed": {k: sum(path["passed"] for path in v["paths"].values()) for k, v in docs.items()},
        "fresh_peer": {k: v["counts"]["fresh_peer"] for k, v in docs.items()},
    }


COLLECT = {
    "autonomy": _autonomy,
    "skills": _skills,
    "environment": _environment,
    "joint": _joint,
    "nanobot": _recorded_turns,
}
