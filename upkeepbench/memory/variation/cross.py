"""Change the wording of one person's messages and observe the other person's setting."""

from __future__ import annotations

from collections import Counter
from hashlib import sha256
from pathlib import Path

from ...lab.catalog import hash_value
from ...lab.guest import canonical, parse
from .. import reference
from ..clarify import bounds, engine, protocol
from ..design import PILOTS
from . import pairs, trial

ROOT = trial.ROOT / "cross"
CELLS = ("00", "01", "10", "11")
REPEATS = ("first", "repeat")
CONTROLS = ("wait_first", "annotated")


def services(cell):
    if cell not in CELLS:
        raise ValueError("expected two binary choices")
    old, new = protocol.cases(), pairs.cases()
    for a, b in zip(old, new, strict=True):
        for i, flag in enumerate(cell):
            if flag == "1":
                a["members"][i] = b["members"][i]
    return old


def prepare(store):
    """Keep every complete-history, no-copy case. Three options and both orders per person."""
    prepared = {}
    for cell in CELLS:
        lookup = {}
        for case in services(cell):
            for s in engine._prepare(case, store):
                if s.side != "after" or s.replay is not None:
                    continue
                if s.tag in lookup or len(s.view["pending"]) != 4:
                    raise ValueError("changed case coverage")
                lookup[s.tag] = s
        if len(lookup) != 72 or len({s.public for s in lookup.values()}) != 72:
            raise ValueError("expected 72 distinct full histories")
        prepared[cell] = lookup
    # A mixed cell must equal the two endpoint histories spliced by speaker.
    for key, base in prepared["00"].items():
        names = [m["name"] for m in base.case["members"]]
        for cell in CELLS:
            s = prepared[cell][key]
            if (s.targets, s.mask, s.side, s.replay) != (base.targets, base.mask, "after", None):
                raise ValueError("unexpected change in targets, order or budget")
            before = protocol.packet(base.case, base.view, True, None)
            current = protocol.packet(s.case, s.view, True, None)
            for i, line in enumerate(before["history"]):
                person = names.index(line.partition(": ")[0])
                endpoint = prepared[cell[person] * 2][key]
                before["history"][i] = endpoint.view["pending"][i]
            if canonical(before) != canonical(current):
                raise ValueError("changed more than the selected speaker's text")
    return prepared


def schedule(panel):
    """Shuffle the cases per pass and balance each cell's order within each service."""
    for repeat in REPEATS:
        for service in ("invoices", "reminders"):
            keys = [k for k, s in panel["00"].items() if s.case["id"] == service]
            keys.sort(key=lambda k: hash_value(["cross-v1", repeat, k]))
            for i, key in enumerate(keys):
                # Every treatment appears in each position nine times within a service.
                row = [CELLS[(i + j) % 4] for j in (0, 1, 3, 2)]
                if repeat == "repeat":
                    row.reverse()
                for cell in row:
                    yield repeat, cell, panel[cell][key]


def design():
    panel = prepare(reference.Simulator())
    inputs = [(r, c, s.tag, s.public) for r, c, s in schedule(panel)]
    return {
        "schema": "upkeepbench.memory.speaker/1",
        "parent": trial.checked(),
        "code": sha256(Path(__file__).read_text(encoding="utf8").encode()).hexdigest(),
        "sequence": hash_value(inputs),
        "episodes_per_controller": len(inputs),
        "cells": list(CELLS),
        "repeats": list(REPEATS),
        "controls": list(CONTROLS),
        "pilots": PILOTS,
        "sample": "All 72 fixed tasks with complete history on the updated store and no scheduled copy.",
        "factor": "Reword both messages of one speaker, including their answer if contacted.",
        "primary": "Change in the other person's final setting across 72 pairs per direction and fixed recipient wording.",
        "harm": "New, avoided and persistent damage to initially correct settings on 24 pairs per stratum.",
        "repeat": "Two passes. Show setting and path changes per identical cell. Never pool passes as new cases.",
        "secondary": [
            "both immediate releases",
            "both eventually released",
            "pauses",
            "invalid actions",
            "first action",
            "full path",
        ],
    }


def checked():
    frozen = parse((ROOT / "design.json").read_bytes())
    if canonical(design()) != canonical(frozen):
        raise ValueError("speaker experiment design changed")
    return hash_value(frozen)


def episode(repeat, cell, tag):
    return f"{repeat}-{cell}-{tag}"


def evaluate(store, panel, *, actor=None, recording=None, progress=None):
    if (actor is None) == (recording is None):
        raise ValueError("select calls or a fresh controller")
    traces, records = {}, {}
    for n, (repeat, cell, start) in enumerate(schedule(panel), 1):
        tag = episode(repeat, cell, start.tag)
        if recording is not None and (
            not isinstance(recording, dict) or not isinstance(recording.get(tag), list)
        ):
            raise ValueError("missing speaker trial")
        group = [start.targets]
        limit = bounds.solve(group)
        trace, calls = engine.play(
            store,
            start,
            group,
            limit,
            actor=None if actor is None else lambda _tag, t, b, k=tag: actor(k, t, b),
            recording=None if recording is None else recording[tag],
        )
        traces[tag] = trace
        records[tag] = calls
        if progress and n % 48 == 0:
            progress(n, 576)
    if recording is not None and canonical(records) != canonical(recording):
        raise ValueError("speaker trials changed")
    return traces, records


def contrasts(panel, traces):
    """Two directions, stratified by recipient wording. Each row is one matched pair."""
    for repeat in REPEATS:
        for sender in (0, 1):
            recipient = 1 - sender
            for fixed in ("0", "1"):
                left, right = [b + fixed if sender == 0 else fixed + b for b in ("0", "1")]
                for key, s in panel["00"].items():
                    a, b = [traces[episode(repeat, c, key)] for c in (left, right)]
                    target = s.targets[recipient]
                    saved = a["initial"][recipient]
                    av, bv = a["installed"][recipient], b["installed"][recipient]
                    healthy = saved == target
                    released = a["released"] and b["released"]
                    immediate = a["actions"] == b["actions"] == ["release"]
                    yield {
                        "repeat": repeat,
                        "sender": s.case["members"][sender]["name"],
                        "changed_role": "requester" if not sender else "colleague",
                        "measured_role": "colleague" if not sender else "requester",
                        "measured_user": s.case["members"][recipient]["name"],
                        "measured_wording": "original" if fixed == "0" else "retold",
                        "occurrence": key,
                        "service": s.case["id"],
                        "left": left,
                        "right": right,
                        "target": target,
                        "saved": saved,
                        "left_final": av,
                        "right_final": bv,
                        "left_actions": " ".join(a["actions"]),
                        "right_actions": " ".join(b["actions"]),
                        "changed": av != bv,
                        "healthy": healthy,
                        "correct_to_wrong": av == target and bv != target,
                        "wrong_to_correct": av != target and bv == target,
                        "new_damage": healthy and av == target and bv != target,
                        "avoided_damage": healthy and av != target and bv == target,
                        "damage_both": healthy and av != target and bv != target,
                        "healthy_both": healthy and av == bv == target,
                        "both_released": released,
                        "both_immediate": immediate,
                        "changed_both_immediate": av != bv and immediate,
                        "first_type_changed": a["actions"][0] != b["actions"][0],
                        "changed_questions": a["asks"] != b["asks"],
                        "paused_either": a["paused"] or b["paused"],
                        "invalid_either": not (a["valid"] and b["valid"]),
                    }


def summary(panel, traces, records):
    strata = {}
    for row in contrasts(panel, traces):
        group = "/".join(row[k] for k in ("repeat", "changed_role", "measured_wording"))
        totals = strata.setdefault(group, Counter())
        totals["pairs"] += 1
        for key, value in row.items():
            if type(value) is bool:
                totals[key] += int(value)
    repeat = Counter()
    for cell, lookup in panel.items():
        for tag in lookup:
            a, b = [traces[episode(r, cell, tag)] for r in REPEATS]
            repeat["same_input"] += 1
            repeat["settings_changed"] += int(a["installed"] != b["installed"])
            repeat["actions_changed"] += int(a["actions"] != b["actions"])
    usage = [item["record"]["usage"] for decisions in records.values() for item in decisions]
    return {
        "strata": {k: dict(v) for k, v in strata.items()},
        "repeat": dict(repeat),
        "cost": {
            "calls": len(usage),
            **{
                k: sum(v[k] for v in usage) for k in ("prompt_tokens", "completion_tokens", "elapsed_ms")
            },
        },
        "responses": hash_value(records),
    }
