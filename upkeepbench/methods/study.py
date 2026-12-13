"""Replay both diagnostics, authenticating the inputs separately from derived statistics."""
from __future__ import annotations

from hashlib import sha256

from ..lab.catalog import hash_value
from ..lab.guest import canonical
from ..watch.evidence import Recorded
from ..watch.score import score
from ..watch.study import read, load_study, check as check_watch
from . import system, formatting, transfer, availability, comparisons

SMALL = ("coder", "granite")
MODELS = (*SMALL, "large")
ARCHIVES = [*(k + ".json" for k in SMALL), *(k + "-system.json" for k in MODELS),
            *(k + "-availability.json" for k in SMALL)]
DESIGNS = ["format-design.json", "system-design.json", "transfer-design.json", "availability-design.json"]


def integrity(study):
    files = [*DESIGNS, *ARCHIVES, "evidence.json", "results.json"]
    return {name: sha256((study / name).read_bytes()).hexdigest() for name in files}


def formats(study, original):
    design = read(study / "format-design.json")
    source = load_study(original)
    if (design["panel"] != source["coder"]["identity"]["panel"]
            or design["archives"] != {k: hash_value(source[k]) for k in SMALL}
            or design["fresh_models"] != list(SMALL) or design["schema"] != formatting.FORMAT
            or design["decision_count"] != 112):
        raise ValueError("source panel or format design changed")
    stats = {}
    for model in SMALL:
        trial = read(study / (model + ".json"))
        if (trial["identity"] != source[model]["identity"] or trial["label"] != model
                or trial["specification"] != hash_value(design)
                or trial["schema"] != hash_value(formatting.FORMAT)):
            raise ValueError("inconsistent format provenance")
        rows = trial["rows"]
        formatting.verify(original, model, rows)
        stats[model] = formatting.analysis(rows, source[model])
    return stats


def systems(study, original, runtime):
    design = read(study / "system-design.json")
    if canonical(design) != canonical(system.design(original)):
        raise ValueError("system design changed")
    source = load_study(original)
    records = {name: source[name] for name in MODELS}
    calls = {}
    for model in MODELS:
        trial = read(study / (model + "-system.json"))
        if (trial["identity"] != source[model]["identity"] or trial["label"] != model
                or trial["specification"] != hash_value(design)):
            raise ValueError("inconsistent editor provenance")
        for whole in (False, True):
            key = model + ("-whole" if whole else "-selective")
            records[key] = system.rebuild(trial, runtime, whole=whole)
        calls[model] = len(trial["editors"])
    return records, calls


def restraint(study):
    """Post hoc diagnostic. Watch requires no file changes on these four decisions."""
    stats = {}
    for phase, suffix, arms in (("format", "", formatting.ARMS),
                                ("availability", "-availability", availability.ARMS)):
        stats[phase] = {}
        for model in SMALL:
            trials = read(study / (model + suffix + ".json"))["rows"]
            rows = [r for r in trials if r["key"] in ("start", "proposal", "yes", "no")]
            if len(rows) != 32:
                raise ValueError("missing restraint observations")
            data = {"n": len(rows)}
            for a in arms:
                cases = [[r["family"], r["key"]] for r in rows if r["arms"][a]["edits"]]
                invalid = sum(not r["arms"][a]["valid"] for r in rows)
                data[a] = dict(edited=len(cases), cases=cases, invalid=invalid,
                               valid_untouched=len(rows) - invalid - len(cases))
            stats[phase][model] = data
    return stats


def evaluate(study, original, runtime, *, workers=4):
    previous = check_watch(original)
    data = formats(study, original)
    followup = availability.check(study, original)
    records, calls = systems(study, original, runtime)
    outcomes = score(records, runtime, workers=workers, controls=())
    for model in MODELS:
        if canonical(outcomes["totals"][model]) != canonical(previous["totals"][model]):
            raise ValueError("direct baseline did not reproduce")
    spec = read(study / "transfer-design.json")
    if spec["seed"] != transfer.SOURCE or spec["targets"] != list(transfer.SEEDS):
        raise ValueError("transfer panel changed")
    unique = {k: v for k, v in records.items() if not k.endswith("-whole")}
    diagnostic = transfer.evaluate(unique, runtime, workers=workers)
    if diagnostic["totals"]["reference"]["passed"] != len(transfer.PAIRS):
        raise ValueError("transfer control failed")
    return dict(format=data, systems=outcomes, editor_calls=calls, transfer=diagnostic, restraint=restraint(study),
                contrasts=comparisons.analyze(outcomes["rows"], MODELS), availability=followup)


def check(study, original):
    if read(study / "sha256.json") != integrity(study):
        raise ValueError("archive checksum mismatch")
    runtime = Recorded(read(study / "evidence.json"))
    actual = evaluate(study, original, runtime, workers=1)
    runtime.finish()
    if canonical(actual) != canonical(read(study / "results.json")):
        raise ValueError("inconsistent results")
    return actual
