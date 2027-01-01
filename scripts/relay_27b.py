"""Record or check the later 27B run of the frozen two-service study."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import audit_relay, relay_receipts, relay_report
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical, parse
from upkeepbench.relay import archive, catalog, engine, study, transfer
from upkeepbench.relay.runtime import Runtime

ROOT = study.ROOT / "late-large"
DESIGN = "970ba8ff043ff583c1458621159320fa7d58585f4af2bc5a11c2afe0271bded9"
ORIGINAL = "f34b5d09117eb0c705a0e32270022a319f376ae9ec0345f7fbeb00187f4e5c44"
FILES = ("large", "ledger", "results")


def design():
    spec = study.frozen()
    if hash_value(spec) != DESIGN:
        raise ValueError("unexpected two-service study design")
    return spec


def validate_header(raw, spec):
    if not isinstance(raw, dict) or not isinstance(raw.get("rows"), list):
        raise TypeError("missing relay replies")
    actual = {k: v for k, v in raw.items() if k != "rows"}
    if canonical(actual) != canonical(study.header("large", spec)):
        raise ValueError("expected the registered large model and study")


def reproduce(raw, runtime, spec):
    """Use the original replay, grading and transfer code with a separate ledger."""
    validate_header(raw, spec)
    result = archive._run("large", runtime, {"large": raw}, spec)
    result["diagnostics"] = archive._diagnostics(result)
    result["calls"] = len(raw["rows"])
    result["usage"] = engine.usage(raw["rows"])
    return {"large": raw, "ledger": runtime.export(), "results": result}


def index(bundle):
    matches, jobs = overlap(bundle["ledger"])
    return {
        "schema": "upkeepbench.relay.late-large/1",
        "design": DESIGN,
        "original_index": ORIGINAL,
        "shared": {"batches": matches, "jobs": jobs},
        "files": {key: hash_value(bundle[key]) for key in FILES},
    }


def overlap(ledger):
    """Count inputs shared with the original collection and compare every output."""
    previous = archive.read(study.ROOT / "index.json")
    if hash_value(previous) != ORIGINAL:
        raise ValueError("original collection index changed")
    old = archive.read(study.ROOT / "ledger.json")
    report = archive.read(study.ROOT / "results.json")
    if (
        hash_value(old) != previous["ledger"]
        or hash_value(report) != previous["results"]
    ):
        raise ValueError("original worker records or results changed")
    if canonical(transfer.manifest()) != canonical(
        report["preflight"]["transfer"]["workload"]
    ):
        raise ValueError("transfer tasks differ from the original collection")
    seen = {hash_value(row["source"]): row for row in old["entries"]}
    batches = jobs = 0
    for row in ledger:
        key = hash_value(row["source"])
        if key in seen:
            if canonical(seen[key]) != canonical(row):
                raise ValueError("shared worker outputs disagree")
            batches += 1
            jobs += row["source"]["count"]
    return batches, jobs


def check(bundle, manifest):
    spec = design()
    ledger = bundle["ledger"]
    if not isinstance(ledger, list):
        raise TypeError("expected a separate ordered ledger")
    if canonical(manifest) != canonical(index(bundle)):
        raise ValueError("supplement files differ from their index")
    actual = reproduce(bundle["large"], Runtime(records=ledger), spec)
    if canonical(actual) != canonical(bundle):
        raise ValueError("relay replay differs from the saved results")
    return actual["results"]


def handoff_counts(result):
    """Post hoc checks on the retained notes, saved settings and paired service outcomes."""
    rows = {(r["id"], r["bit"], r["arm"]): r for r in result["rows"]}
    note_hits = 0
    pairs = {"settings": [], "passed": []}
    for worklist in catalog.pairs():
        for bit in (0, 1):
            key = f"{worklist.id}-{bit}-"
            note = result["log"][key + "own"][1]["note"]
            targets = {
                name: catalog.target(worklist, bit, 30, name) for name in worklist.names
            }
            note_hits += all(
                value in note for entry in targets.values() for value in entry["owner"]
            )
            for name, target in targets.items():
                expected = [*target["owner"], target["peer"][1]]
                observations = []
                for arm in ("own", "erased"):
                    step = result["log"][key + arm][2]
                    row = rows[worklist.id, bit, arm]
                    day = row["services"][name]["days"]["30"]
                    # The protocol fixes the colleague's format. These three fields
                    # include both owner settings and the colleague's destination.
                    if day["settings"] != (step["settings"][name] == expected):
                        raise ValueError(
                            "day 30 settings disagree with the authorization"
                        )
                    observations.append(day)
                for field, effects in pairs.items():
                    effects.append(tuple(day[field] for day in observations))
    return {
        "notes_containing_all_four_values": note_hits,
        "day_30": {
            field: {
                "own": sum(a for a, b in values),
                "erased": sum(b for a, b in values),
                "only_own": values.count((True, False)),
                "only_erased": values.count((False, True)),
                "both": values.count((True, True)),
                "neither": values.count((False, False)),
            }
            for field, values in pairs.items()
        },
    }


def load(folder):
    bundle = {}
    for key in (*FILES, "index"):
        path = folder / (key + ".json")
        if path.is_symlink() or not path.is_file():
            raise ValueError("expected the complete relay supplement")
        bundle[key] = parse(path.read_bytes())
    manifest = bundle.pop("index")
    return bundle, manifest


def build(source, out, cache, workers):
    if out.exists() or out.is_symlink():
        raise ValueError("choose a new output directory")
    raw = parse(source.read_bytes())
    bundle = reproduce(raw, Runtime(cache, workers=workers), design())
    manifest = index(bundle)
    check(bundle, manifest)
    out.mkdir(parents=True)
    for key, doc in {**bundle, "index": manifest}.items():
        with (out / (key + ".json")).open("x", encoding="utf8", newline="\n") as f:
            f.write(canonical(doc) + "\n")


def page(result, receipts):
    """Display both collections while preserving the earlier archive and its counts."""
    original = archive.check()
    if "large" in original["models"] or "large" not in original["unavailable"]:
        raise ValueError("the original collection has changed")
    models = {**original["models"], "large": result}
    return relay_report.render(
        {
            "models": models,
            "orders": relay_receipts.pack(models, receipts),
            "applications": original["applications"],
            "worklists": original["worklists"],
        }
    )


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_mutually_exclusive_group(required=True)
    modes.add_argument(
        "--check", action="store_true", help="verify the supplement offline"
    )
    modes.add_argument(
        "--rerun",
        action="store_true",
        help="repeat every batch in fresh Docker workers",
    )
    modes.add_argument(
        "--record", type=Path, help="run Docker on a collected 27B transcript"
    )
    cli.add_argument(
        "--folder", type=Path, default=ROOT, help="supplement to check or rerun"
    )
    cli.add_argument("--out", type=Path, help="new directory for --record")
    cli.add_argument("--cache", type=Path, default=Path("runs/wheels"))
    cli.add_argument("--workers", type=int, default=2)
    cli.add_argument("--html", type=Path, help="new offline report in Chinese")
    args = cli.parse_args(argv)
    if bool(args.record) != bool(args.out) or (args.record and args.folder != ROOT):
        cli.error("use --record and --out together without --folder")
    try:
        if args.record:
            build(args.record, args.out, args.cache, args.workers)
        bundle, manifest = load(args.out or args.folder)
        result = check(bundle, manifest)
        audit = audit_relay.audit(result, bundle["ledger"], bundle["large"])
        if args.rerun:
            actual = reproduce(
                bundle["large"], Runtime(args.cache, workers=args.workers), design()
            )
            if canonical(actual) != canonical(bundle):
                raise ValueError("fresh worker results disagree")
        if args.html:
            document = page(result, audit["receipts"])
            args.html.parent.mkdir(parents=True, exist_ok=True)
            with args.html.open("x", encoding="utf8", newline="\n") as stream:
                stream.write(document)
        print("Local 27B (later acquisition)", result["usage"])
        print(
            "Distinct software batches",
            len(bundle["ledger"]),
            "jobs",
            sum(r["source"]["count"] for r in bundle["ledger"]),
        )
        shared = manifest["shared"]
        print(
            "Also in the original collection",
            shared["batches"],
            "batches",
            shared["jobs"],
            "jobs",
        )
        print(
            "Checked against replies and software outputs",
            audit["service_days"],
            "service days",
            audit["transfer_cases"],
            "transfer cases",
        )
        print("Valid handoffs", result["diagnostics"]["valid_handoffs"], "of 8")
        print("Supplementary counts", handoff_counts(result))
        print("New orders", result["transfer"]["service_passes"])
        for arm in ("own", "erased"):
            scores = result["summary"][arm]
            print(
                arm,
                "strict",
                scores["strict"],
                "final",
                scores["latest"],
                "out of",
                scores["n"],
            )
    except (
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        OSError,
        RuntimeError,
        OverflowError,
    ) as error:
        cli.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
