"""Replay the public Field pilot, optionally including all counterfactuals and merge tests."""
from __future__ import annotations

import argparse
import sys
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from upkeepbench.field.analysis import summarize_evidence
from upkeepbench.field.grade import grade
from upkeepbench.field.intervene import intervene
from upkeepbench.field.merge import experiment, run
from upkeepbench.field.panel import load, manifest
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.experiment import save
from upkeepbench.lab.guest import parse

ARCHIVE = ROOT / "studies" / "field-v0.3"
FIELD = ("pilot", "hold", "first", "latest")
MERGE = ("pilot", "latest", "reference")

# The corrected editor rejects a repeated match even when the occurrences
# overlap. Check the exact edit against the original pre-trial digest. Never
# execute reconstructed source or substitute an updated hash in design.json.
_OVERLAP_FIX = b'''                source = draft[key]
                if not old or old not in source or source.find(old) != source.rfind(old):
                    raise ValueError("replacement must match once")
                text = source.replace(old, action["new"], 1)'''
_ORIGINAL = b'''                if not old or draft[key].count(old) != 1:
                    raise ValueError("replacement must match once")
                text = draft[key].replace(old, action["new"], 1)'''


def check_module(module, content, digest):
    if module == "engine" and content.count(_OVERLAP_FIX) == 1:
        content = content.replace(_OVERLAP_FIX, _ORIGINAL, 1)
    if sha256(content).hexdigest() != digest:
        raise ValueError(f"frozen code changed in {module}")


def check_replacements(value):
    """Check for possible self-overlap in every archived edit, regardless of target."""
    if isinstance(value, list):
        return sum(map(check_replacements, value))
    if not isinstance(value, dict):
        return 0
    found = 0
    if value.get("op") == "replace":
        old = value.get("old")
        # Overlapping matches require a proper nonempty prefix that is also
        # a suffix. This condition covers non-periodic patterns such as "aba".
        if not isinstance(old, str) or not old or any(
            old.endswith(old[:n]) for n in range(1, len(old))
        ):
            raise ValueError("cannot certify replacement against the original editor")
        found = 1
    return found + sum(map(check_replacements, value.values()))


def check_source():
    design = parse((ARCHIVE / "design.json").read_bytes())
    if hash_value(design) != "55fca747315f0ed9292cb8c97153f4520e1d9be45e5f1acb1bf6da16ef3895c9":
        raise ValueError("study design changed")
    for module, digest in design["source_hashes"].items():
        file = ROOT / "upkeepbench" / "field" / (module + ".py")
        check_module(module, file.read_bytes(), digest)
    scenarios = load(42)
    info = manifest(scenarios)
    if info["cases"] != design["manifest"]["cases"][:4]:
        raise ValueError("scenarios changed")
    data = parse((ARCHIVE / "actions.json").read_bytes())
    check_replacements(data)
    if data["manifest"] != info:
        raise ValueError("wrong action panel")
    return scenarios, data


def review_merge(report, actions):
    rows = report["rows"]
    if report["parent_sha256"] != hash_value(actions["actions"]):
        raise ValueError("unexpected parent log")
    if len(rows) != 16 or len({(r["family"], r["approved"], r["accepted"]) for r in rows}) != 16:
        raise ValueError("incomplete merge battery")
    return {"version": report["version"], "battery": report["battery"],
            "summary": report["summary"], "rows_sha256": hash_value(rows)}


def verify(args):
    panel, log = check_source()
    design = parse((ARCHIVE / "results.json").read_bytes())["development"]
    args.out.mkdir(parents=True, exist_ok=False)
    evidence = {}
    for name in (FIELD if args.full else ("pilot",)):
        decisions = log if name == "pilot" else intervene(panel, log, name)
        if not args.from_reports:
            report = grade(panel, log=decisions, workers=args.workers)
            save(args.out / f"eval-{name}.json", report)
        else:
            report = parse((args.from_reports / f"eval-{name}.json").read_bytes())
        if report["action_sha256"] != hash_value(decisions["actions"]):
            raise ValueError("wrong action digest")
        value = summarize_evidence(report, panel)
        if value != design["field"][name]:
            raise ValueError(f"Field replay mismatch in {name}")
        evidence[name] = value
        print("Field matches", name, flush=True)

    if args.full:
        folder = args.out / "forms"
        answers = {}
        for i in range(4):
            packet = experiment(panel, log, i)
            reply = parse((ARCHIVE / "merge" / f"answers-{i}.json").read_bytes())
            check_replacements(reply)
            if packet.keys() != reply.keys():
                raise ValueError(f"wrong merge form {i}")
            answers.update(reply)
            save(folder / f"packet-{i}.json", packet)
            save(folder / f"answers-{i}.json", reply)
        for name in MERGE:
            if args.from_reports:
                report = parse((args.from_reports / f"merge-{name}.json").read_bytes())
            else:
                kw = {"folder": folder} if name == "pilot" else {"policy": name}
                report = run(panel, log, workers=args.workers, **kw)
                save(args.out / f"merge-{name}.json", report)
            if name == "pilot" and any(r["reply_sha256"] != hash_value(answers[r["key"]])
                                        for r in report["rows"]):
                raise ValueError("merge action mismatch")
            value = review_merge(report, log)
            if value != design["merge"][name]:
                raise ValueError(f"merge replay mismatch in {name}")
            evidence["merge-" + name] = value
            print("Merge matches", name, flush=True)
    save(args.out / "checked.json", evidence)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", required=True, type=Path)
    cli.add_argument("--workers", type=int, default=2)
    cli.add_argument("--full", action="store_true")
    cli.add_argument("--from-reports", type=Path, help="check existing files without Docker")
    verify(cli.parse_args())
