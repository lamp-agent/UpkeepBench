"""Rebuild the complete allocation ledger from the recorded actions and verified Rounds rows."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256

from ..lab.guest import canonical
from ..watch.study import read
from . import contrast_calls, desks, pilot, protocol, score, study, shortcuts, stress

EXPECTED = ("large", "granite")
SOURCES = ("archive", "score", "client", "__main__", "stress", "shortcuts", "twins", "contrast_calls")


def evaluate(root=study.ROOT):
    spec = study.frozen(root)
    grades = desks.load()
    usage, paths = {}, {}
    for label in EXPECTED:
        archive = read(root / (label + ".json"))
        paths[label] = study.replay(archive, label, spec)
        by_mode = {}
        for mode in protocol.MODES:
            count = Counter()
            for row in archive["rows"]:
                if row["tag"].startswith(mode + "-"):
                    count.update(row["record"]["usage"])
                    count["calls"] += 1
            by_mode[mode] = dict(count)
        usage[label] = by_mode
    trial = read(root / "pilot.json")
    paths["pilot"] = dict(primary=pilot.replay(trial, spec))
    usage["pilot"] = dict(calls=len(trial["rows"]), telemetry=None)
    data = score.report(paths, grades)
    data["shortcut"] = score.evaluate(shortcuts.naive(), grades, data["limits"])
    data["contrast"] = stress.audit(root, grades)
    for label in EXPECTED:
        source = read(root / ("contrast-" + label + ".json"))
        actions = contrast_calls.replay(source, label, root)
        data["contrast"][label] = stress.summarize(actions, grades)
        count = Counter(calls=len(source["rows"]))
        for row in source["rows"]:
            count.update(row["record"]["usage"])
        usage[label]["contrast"] = dict(count)
    data.update(usage=usage, panel=spec["panel"])
    return data


def integrity(root=study.ROOT):
    files = ("design", "pilot", "twins-design", "twins-pilot", "results", *EXPECTED,
             "contrast-design", "contrast-granite", "contrast-large")
    return dict(artifacts={k: sha256((root/(k + ".json")).read_bytes()).hexdigest() for k in files},
                scoring={k: study.code_hash(k) for k in SOURCES})


def check(root=study.ROOT):
    if integrity(root) != read(root / "sha256.json"):
        raise ValueError("Attention archive or scorer changed")
    data = evaluate(root)
    if canonical(read(root / "results.json")) != canonical(data):
        raise ValueError("recorded results differ from replay")
    return data
