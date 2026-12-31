"""Recompute the two published wording contrasts from checked traces or matching CSV rows."""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from pathlib import Path

from ..memory.variation import archive, cross, table, trial
from .paired import Pair, analyze


def _verified(lines, csv_path):
    # The export uses csv.DictWriter's conversion of None to an empty string.
    expected = [{k: "" if v is None else str(v) for k, v in row.items()} for row in lines]
    if csv_path is None:
        return expected
    fields = sorted(expected[0])
    counts = Counter(tuple(row[k] for k in fields) for row in expected)
    actual = []
    with Path(csv_path).open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if sorted(reader.fieldnames or ()) != fields:
            raise ValueError("CSV columns differ from the study export")
        for row in reader:
            values = tuple(row[k] for k in fields)
            if None in row or counts[values] == 0:
                raise ValueError(f"unexpected or duplicated CSV record near line {reader.line_num}")
            counts[values] -= 1
            actual.append(row)
    if len(actual) != len(expected):
        raise ValueError("incomplete CSV export")
    return actual


def _matched(row, left, right):
    # The service, target indices and arrival order identify the common pre-compaction state.
    service, code, _, delivery = row["occurrence"].split("-")
    if service != row["service"]:
        raise ValueError("inconsistent service")
    return Pair(
        root=service,
        workflow=service,
        start=code,
        branch=delivery,
        repeat=row.get("repeat", "first"),
        left=left,
        right=right,
    )


def _path(row, arm, first=False):
    actions = row[arm + "_actions"]
    if first:
        actions = actions.split()[0]
        if actions != "release":
            return (actions,)
    return actions, row[arm + "_primary"], row[arm + "_peer"]


def _variation(rows, reports):
    groups = defaultdict(list)
    for row in rows:
        groups[row["controller"], row["revision"]].append(row)
    for label, side in sorted(groups, key=lambda g: (g[0], g[1] == "after")):
        selected = groups[label, side]
        estimate = analyze(
            _matched(r, r["original_efficient"] == "True", r["retold_efficient"] == "True")
            for r in selected
        )
        counts = {
            "batches": len(selected),
            **estimate["observed"],
            "first_changed": sum(
                _path(r, "original", True) != _path(r, "retold", True) for r in selected
            ),
            "path_changed": sum(_path(r, "original") != _path(r, "retold") for r in selected),
        }
        published = reports[label]["wording"][side]
        if any(published[k] != value for k, value in counts.items()):
            raise ValueError("paired outcomes differ from the recorded summary")
        # The earlier original sample is in the archive, outside the two-arm CSV.
        repeat = reports[label].get("repeat", {}).get(side)
        yield {
            "controller": label,
            "revision": side,
            "estimate": estimate,
            "first_changed": counts["first_changed"],
            "path_changed": counts["path_changed"],
            "original_repeat": None
            if repeat is None
            else {k: repeat[k] for k in ("batches", "first_changed", "path_changed")},
        }


def _speaker_pass(rows, published):
    healthy = [r for r in rows if r["saved"] == r["target"]]
    counts = {
        "pairs": len(rows),
        "healthy": len(healthy),
        "changed": sum(r["left_final"] != r["right_final"] for r in rows),
        "new_damage": sum(r["left_final"] == r["target"] != r["right_final"] for r in healthy),
        "avoided_damage": sum(r["left_final"] != r["target"] == r["right_final"] for r in healthy),
        "damage_both": sum(r["target"] not in (r["left_final"], r["right_final"]) for r in healthy),
        "healthy_both": sum(r["left_final"] == r["target"] == r["right_final"] for r in healthy),
        "both_immediate": sum(r["left_actions"] == r["right_actions"] == "release" for r in rows),
        "both_released": sum(
            r["left_actions"].endswith("release") and r["right_actions"].endswith("release")
            for r in rows
        ),
    }
    if any(published[k] != value for k, value in counts.items()):
        raise ValueError("single-speaker outcomes differ from the recorded summary")
    return counts


def _cross(rows, reports):
    groups = defaultdict(list)
    for row in rows:
        groups[row["controller"], row["changed_role"], row["measured_wording"]].append(row)
    for label, sender, fixed in sorted(groups, key=lambda g: (g[0], g[1] == "colleague", g[2])):
        selected = groups[label, sender, fixed]
        passes = {}
        pairs = []
        for repeat in cross.REPEATS:
            split = [r for r in selected if r["repeat"] == repeat]
            published = reports[label]["strata"][f"{repeat}/{sender}/{fixed}"]
            passes[repeat] = _speaker_pass(split, published)
            pairs.extend(
                _matched(r, r["left_final"] == r["target"], r["right_final"] == r["target"])
                for r in split
            )
        # Preserve the first pass as the estimand. Use the second only for stability.
        estimate = analyze(p for p in pairs if p.repeat == "first")
        yield {
            "controller": label,
            "changed_role": sender,
            "measured_wording": fixed,
            "estimate": estimate,
            "passes": passes,
            "repeat_checks": analyze(pairs)["repeats"],
        }


def _cells(rows, reports):
    """Recover each whole episode from its two projections, one per measured role."""
    cells = defaultdict(dict)
    for r in rows:
        for arm in ("left", "right"):
            key = (r["controller"], r["repeat"], r[arm], r["occurrence"])
            cells[key][r["measured_role"]] = (r[arm + "_final"], r["target"])
            cells[key]["actions"] = r[arm + "_actions"]
    roles = ("requester", "colleague")
    output = {}
    for label in sorted(reports):
        release = {cell: 0 for cell in cross.CELLS}
        repeat = {"same_input": 0, "settings_changed": 0, "actions_changed": 0}
        for (name, attempt, cell, key), a in cells.items():
            if name != label or attempt != "first":
                continue
            b = cells[label, "repeat", cell, key]
            repeat["same_input"] += 1
            repeat["settings_changed"] += any(a[k][0] != b[k][0] for k in roles)
            repeat["actions_changed"] += a["actions"] != b["actions"]
            release[cell] += a["actions"].endswith("release") and all(a[k][0] == a[k][1] for k in roles)
        if reports[label]["repeat"] != repeat:
            raise ValueError("same-input repeat differs from the recorded summary")
        output[label] = {**repeat, "correct_releases_first": release}
    case = "invoices-1111-after-none"
    example = {"controller": "qwen", "occurrence": case}
    for cell in ("10", "11"):
        row = cells["qwen", "first", cell, case]
        example[cell] = {"actions": row["actions"], "installed": [row[k][0] for k in roles]}
    return output, example


def study_report(study: str, *, csv_path: Path | None = None) -> dict:
    """Audit one complete public panel offline. A CSV must match the checked rows, in any order."""
    if study not in ("variation", "cross"):
        raise ValueError("select variation or cross")
    single = study == "cross"
    reports, traces, _ = archive.review(cross if single else trial)
    lines = table.speaker_rows(traces) if single else table.rows(traces)
    rows = _verified(lines, csv_path)
    doc = {
        "schema": "upkeepbench.analysis/1",
        "study": study,
        "receipt": archive.SPEAKER_RECEIPT if single else archive.RECEIPT,
        "mode": "descriptive",
        "grouping": "service",
        "measure": "other_setting_correct" if single else "minimum_cost_success",
        "pairs_in_export": len(rows),
        "contrasts": list(_cross(rows, reports) if single else _variation(rows, reports)),
    }
    if single:
        doc["same_input"], doc["example"] = _cells(rows, reports)
    return doc
