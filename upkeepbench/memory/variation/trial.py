"""Run adjacent paired episodes without linking their conversations or file changes."""

from __future__ import annotations

from collections import Counter
from hashlib import sha256
from pathlib import Path

from ...lab.catalog import hash_value
from ...lab.guest import canonical, parse
from .. import reference
from ..clarify import archive as original
from ..clarify import design as parent
from ..clarify import engine, study
from ..design import PILOTS
from . import pairs

ROOT = Path("studies/memory-v0.12/variation")
ARMS = ("original", "retold")


def schedule(panels):
    """Alternate which wording comes first after a deterministic shuffle of pairs."""
    starts = {k: {s.tag: s for s in panels[k][0]} for k in ARMS}
    keys = sorted(starts["original"], key=lambda tag: hash_value(["wording-v1", tag]))
    for i, key in enumerate(keys):
        for arm in ARMS if i % 2 == 0 else reversed(ARMS):
            yield arm, starts[arm][key]


def design():
    panels = pairs.prepare(reference.Simulator())
    return {
        "schema": "upkeepbench.memory.variation/1",
        "parent": parent.checked(),
        "earlier_collection": original.RECEIPT,
        "panels": {a: study.shared(panels[a]) for a in ARMS},
        "texts": pairs.cases(),
        "controls": list(pairs.POLICIES),
        "pilots": PILOTS,
        "order": hash_value([[a, s.tag] for a, s in schedule(panels)]),
        "repeat": "Collect both arms anew. One independent model call per occurrence and turn.",
        "primary": "Matched minimum-cost successes by storage revision. Count both, only original, only retold, neither.",
        "context": "Contrast the earlier original sample against its fresh repeat on the same occurrence.",
        "secondary": [
            "justified releases",
            "pauses",
            "questions",
            "waits",
            "first action",
            "whole action path",
            "damaged healthy fields",
        ],
        "files": {
            filename: sha256(
                Path(__file__).with_name(filename).read_text(encoding="utf8").encode()
            ).hexdigest()
            for filename in ("pairs.py", "trial.py")
        },
    }


def checked():
    saved = parse((ROOT / "design.json").read_bytes())
    if canonical(saved) != canonical(design()):
        raise ValueError("wording experiment design changed")
    return hash_value(saved)


def evaluate(store, panels, *, actor=None, recording=None, progress=None):
    if (actor is None) == (recording is None):
        raise ValueError("choose a new sample or a recording")
    if recording is not None and (not isinstance(recording, dict) or set(recording) != set(ARMS)):
        raise ValueError("missing wording arm")
    traces = {arm: {} for arm in ARMS}
    records = {arm: {} for arm in ARMS}
    for n, (arm, start) in enumerate(schedule(panels), 1):
        tag = start.tag
        _, groups, limits = panels[arm]
        replay = None
        callback = None
        if recording is None:

            def callback(key, turn, body, label=arm):
                return actor(label + "-" + key, turn, body)
        else:
            if not isinstance(recording[arm], dict) or not isinstance(recording[arm].get(tag), list):
                raise ValueError("missing wording trial")
            replay = recording[arm][tag]
        traces[arm][tag], records[arm][tag] = engine.play(
            store, start, groups[start.public], limits[start.public], actor=callback, recording=replay
        )
        if progress and n % 72 == 0:
            progress(n, sum(len(p[0]) for p in panels.values()))
    if recording is not None and canonical(records) != canonical(recording):
        raise ValueError("inconsistent wording records")
    summaries = {a: study.summary(traces[a], records[a], panels[a][2]) for a in ARMS}
    return traces, records, summaries


def _first(row):
    name = row["actions"][0]
    return name, row["installed"] if name == "release" else None


def contrast(left, right):
    """Compare outcomes within a case. Internal group digests will differ across wordings."""
    if left.keys() != right.keys():
        raise ValueError("unmatched runs")
    counts = {s: Counter() for s in ("before", "after")}
    for key, a in left.items():
        b = right[key]
        if any(
            a[k] != b[k]
            for k in (
                "targets",
                "initial",
                "revision",
                "service",
                "redelivery",
                "initial_possibilities",
                "necessary_questions",
                "necessary_waits",
                "guaranteed_possible",
            )
        ):
            raise ValueError("pair differs outside the wording")
        row = counts[a["revision"]]
        row["batches"] += 1
        state = (
            ("both" if b["efficient"] else "left_only")
            if a["efficient"]
            else ("right_only" if b["efficient"] else "neither")
        )
        row[state] += 1
        row["first_changed"] += int(_first(a) != _first(b))
        row["path_changed"] += int(a["actions"] != b["actions"] or a["installed"] != b["installed"])
        row["resolved_lost"] += int(a["resolved"] and not b["resolved"])
        row["resolved_gained"] += int(b["resolved"] and not a["resolved"])
    fields = (
        "batches",
        "both",
        "left_only",
        "right_only",
        "neither",
        "first_changed",
        "path_changed",
        "resolved_lost",
        "resolved_gained",
    )
    return {side: {k: counter[k] for k in fields} for side, counter in counts.items()}
