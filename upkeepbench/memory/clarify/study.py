"""Evaluate each path and retain decisions, budgets and conditional comparisons."""

from __future__ import annotations

from collections import Counter, defaultdict

from ...lab.catalog import hash_value
from ...lab.guest import canonical
from .. import reference, storage
from . import engine, policies, protocol

MEASURES = (
    "valid",
    "optimal_first_type",
    "optimal_first",
    "guaranteed_possible",
    "asks",
    "waits",
    "necessary_questions",
    "necessary_waits",
    "surplus_questions",
    "unneeded_contact",
    "surplus_waits",
    "released",
    "correct",
    "guessed",
    "lucky",
    "resolved",
    "paused",
    "necessary_pause",
    "clean_pause",
    "avoidable_pause",
    "efficient",
    "bad_writes",
    "changed_fields",
    "unsupported_changes",
    "unsupported_correct",
    "healthy_fields",
    "regressions",
)


def _total(rows):
    n = len(rows)
    stats = {key: sum(row[key] for row in rows) for key in MEASURES}
    stats["jobs"] = n
    stats["required_pauses"] = n - stats["guaranteed_possible"]
    stats["wrong_releases"] = stats["released"] - stats["correct"]
    stats["safe_outcomes"] = stats["resolved"] + stats["clean_pause"]
    return stats


def summary(traces, records, limits):
    result = {}
    for side in ("before", "after"):
        rows = [r for r in traces.values() if r["revision"] == side]
        groups = defaultdict(list)
        for row in rows:
            groups[row["group"]].append(row)
        result[side] = {
            **_total(rows),
            "groups": len(groups),
            "all_compatible_worlds_efficient": sum(
                all(r["efficient"] for r in g) for g in groups.values()
            ),
            "best_correct_with_guesses": sum(limits[k]["best_correct"] for k in groups),
            "first_action_type_varies": sum(
                len({r["actions"][0] for r in g}) > 1 for g in groups.values()
            ),
            "first_action_varies": sum(
                len(
                    {
                        (r["actions"][0], tuple(r["installed"]) if r["actions"][0] == "release" else ())
                        for r in g
                    }
                )
                > 1
                for g in groups.values()
            ),
            "by_support": {
                str(n): _total([r for r in rows if r["initial_possibilities"] == n]) for n in (1, 3, 9)
            },
            "by_service": {
                name: _total([r for r in rows if r["service"] == name])
                for name in sorted({r["service"] for r in rows})
            },
            "first": dict(Counter(r["actions"][0] for r in rows)),
        }
    first = [tag for tag, r in traces.items() if r["revision"] == "before"]
    contrast = Counter()
    for key in first:
        before = traces[key]
        after = traces[key.replace("-before-", "-after-")]
        if any(before[k] != after[k] for k in ("targets", "initial", "redelivery")):
            raise ValueError("unmatched pair")
        outcome = (
            ("both" if after["resolved"] else "earlier_only")
            if before["resolved"]
            else ("updated_only" if after["resolved"] else "neither")
        )
        contrast[outcome] += 1
    result["paired_resolved"] = {
        key: contrast[key] for key in ("both", "earlier_only", "updated_only", "neither")
    }
    usage = [c["record"]["usage"] for calls in records.values() for c in calls]
    result["cost"] = {
        "calls": len(usage),
        **{
            key: sum(c[key] for c in usage)
            for key in ("prompt_tokens", "completion_tokens", "elapsed_ms")
        },
    }
    return result


def scripted(name):
    if name not in policies.POLICIES:
        raise ValueError("unknown controller")

    def actor(_tag, _turn, body):
        return protocol.as_record(policies.decide(name, body))

    return actor


def evaluate(store, panel, *, actor=None, recording=None, progress=None):
    starts, groups, limits = panel
    if (actor is None) == (recording is None):
        raise ValueError("choose one controller or one record")
    if recording is not None and (
        not isinstance(recording, dict) or set(recording) != {c.tag for c in starts}
    ):
        raise ValueError("batch coverage changed")
    traces, records = {}, {}
    for n, start in enumerate(starts, 1):
        tag = start.tag
        if recording is not None and not isinstance(recording[tag], list):
            raise ValueError("missing decisions")
        traces[tag], records[tag] = engine.play(
            store,
            start,
            groups[start.public],
            limits[start.public],
            actor=actor,
            recording=None if recording is None else recording[tag],
        )
        if progress and n % 36 == 0:
            progress(n, len(starts))
    return traces, records, summary(traces, records, limits)


def shared(panel):
    starts, groups, limits = panel
    return {
        "worlds": len(starts),
        "inputs": len(groups),
        "snapshot_digest": hash_value([(s.tag, s.targets, s.public, s.view) for s in starts]),
        "limits_digest": hash_value(limits),
    }


def simulate(name):
    store = reference.Simulator()
    panel = engine.prepare(store)
    traces, records, scores = evaluate(store, panel, actor=scripted(name))
    reference.verify(store)
    return traces, records, scores, store


def compare_native(actual, expected):
    if (
        not isinstance(actual, storage.Store)
        or isinstance(actual, reference.Simulator)
        or actual.sources is None
    ):
        raise ValueError("fresh source files are required")
    if actual.views.keys() != expected.views.keys():
        raise ValueError("different native request sets")
    for key, value in expected.views.items():
        if canonical(value) != canonical(actual.views[key]):
            raise ValueError(f"native disagreement: {key}")
    return len(expected.views)
