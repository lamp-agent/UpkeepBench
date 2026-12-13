"""Check study provenance separately from general-purpose model grading."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path

from ..lab.catalog import hash_value
from ..lab.execute import IMAGE
from ..lab.guest import canonical, parse
from ..upgrade.audit import arms
from .catalog import cases, NEW, PAIRS
from .collect import validate
from .protocol import manifest
from .evidence import Recorded
from .score import CONTROLS, score, totals

KEYS = ["start", "update", "review", "proposal"] + [
    choice + suffix for choice in ("yes", "no") for suffix in ("", "-due", "-masked", "-sham", "-loss")
]


def read(path):
    return parse(path.read_bytes())


def validate_design(study):
    design = read(study / "design.json")
    extension = read(study / "extension.json")
    panel = manifest()
    source = Path(__file__).with_name("protocol.py").read_text(encoding="utf8")
    if (design["digest"] != hash_value(panel) or canonical(design["panel"]) != canonical(panel)
            or design["image"] != IMAGE or list(CONTROLS) != design["controls"]
            or design["protocol_sha256"] != sha256(source.encode()).hexdigest()
            or design["budget"] != dict(context=8192, temperature=0, seed=42, completion=1024, notes=600)
            or extension["panel"] != design["digest"]
            or set(design["models"]) != {"coder", "granite"} or set(extension["models"]) != {"large"}):
        raise ValueError("study specification differs from the archived protocol")
    return {**design["models"], **extension["models"]}


def verify_archive(record, digest):
    meta = record["identity"]
    if (meta["model"] != digest or meta["panel"] != hash_value(manifest())
            or meta["seed"] != 307 or meta["context"] != 8192 or meta["slots"] != 1
            or meta["server"] != "b1-f174553e1" or set(record["logs"]) != set(PAIRS)):
        raise ValueError("different model, study panel or inference settings")
    for events in record["logs"].values():
        if [event["key"] for event in events] != KEYS:
            raise ValueError("incomplete or reordered decisions")
        for event in events:
            validate(event["record"])


def load_study(study):
    records = {}
    for label, expected in validate_design(study).items():
        records[label] = read(study / (label + ".json"))
        verify_archive(records[label], expected)
    return records


def verify_audit(rows):
    """Check the scheduled positive and negative tests, including the extra seed."""
    expected = ((seed, s, arm) for seed, s in [*cases(), *cases(911, NEW)] for arm in arms(s))
    for row, (seed, s, arm) in zip(rows, expected, strict=True):
        version, profile, label, _, probes = arm
        observations = row["observations"]
        ok = [v == "match" for v in observations]
        future = all(ok[1:len(probes)])
        if (row["family"] != s.name or row["seed"] != seed or row["arm"] != label
                or row["upgrade"] is not version or row["switch"] is not profile
                or row["valid"] is not True or len(ok) != len(probes) + len(s.protected)
                or row["checks"] != len(ok) or row["matched"] != sum(ok)
                or canonical(row["outcomes"]) != canonical(ok)
                or set(observations) - {"match", "wrong output", "skill failed"}
                or not all(ok[len(probes):])):
            raise ValueError("invalid fixture audit")
        if label.startswith("stale-"):
            if future:
                raise ValueError("missing single-file regression")
        elif (ok[0], future) != (not (version and label == "original"),) * 2:
            raise ValueError("unexpected upgrade outcomes")


def check(study):
    verify_audit(read(study / "audit.json"))
    records = load_study(study)
    results = read(study / "results.json")
    keys = [(row["policy"], row["family"]) for row in results["rows"]]
    if (results["archives"] != {k: hash_value(v) for k, v in records.items()}
            or results["panel"] != hash_value(manifest())
            or keys != [(k, name) for k in (*records, *CONTROLS) for name in PAIRS]
            or totals(results["rows"]) != results["totals"]):
        raise ValueError("inconsistent results")
    runtime = Recorded(read(study / "evidence.json"))
    if canonical(score(records, runtime, workers=1)) != canonical(results):
        raise ValueError("recorded evidence and model logs do not reproduce the scores")
    runtime.finish()
    return results
