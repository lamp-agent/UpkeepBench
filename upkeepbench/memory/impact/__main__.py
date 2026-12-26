"""Measure how a Nanobot compaction change affects shared batches after restart."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from ...incidents.study import save
from ...lab.guest import parse
from . import evidence, fixtures, scoring


def parser():
    cli = argparse.ArgumentParser(prog="python -m upkeepbench.memory.impact", description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="compare the parent and the fix offline")
    demo.add_argument("--reverse", action="store_true", help="demonstrate a regression and exit 1")
    demo.add_argument("--out", type=Path, help="also write a self-contained report")
    check = commands.add_parser("check", help="verify every published revision")
    compare = commands.add_parser("compare", help="test two full commit IDs from a local repository")
    for name in ("base", "candidate"):
        compare.add_argument("--" + name, required=True)
    compare.add_argument("--out", required=True, type=Path, help="new JSON file")
    inspect = commands.add_parser("inspect", help="recompute a saved comparison and its exit status")
    inspect.add_argument("report", type=Path)
    for entry in (check, compare, inspect):
        entry.add_argument(
            "--checkout",
            type=Path,
            required=entry is compare,
            help="local Nanobot repository. On check or inspect, repeat the native reads",
        )
        entry.add_argument("--workers", type=int, choices=range(1, 9), default=2, metavar="N")
    return cli


def summary(sha, outcome):
    s = outcome["summary"]
    totals = "  ".join(f"{k}={s[k]}" for k in (*scoring.ORDER, "invalid"))
    print(sha[:12], totals)
    print(
        f"  Guaranteed {s['guaranteed']}/{len(outcome['batches'])}  "
        f"questions {s['questions']}  waits {s['waits']}  "
        f"workspace problems {s['problem_workspaces']}  failing controls {s['control_failures']}"
    )


def show(report):
    base, candidate = report["base"], report["candidate"]
    old, new = report["outcomes"][base], report["outcomes"][candidate]
    summary(base, old)
    summary(candidate, new)
    c = report["changes"]
    print(
        f"{c['status']}  higher burden {len(c['worse'])}  lower burden {len(c['better'])}  "
        f"unscored {len(c['invalid'])}  workspaces losing pending records {len(c['lost_pending'])}"
    )
    if c["candidate_problems"]:
        key = next(iter(c["candidate_problems"]))
        print("Workspace check:", key, ", ".join(c["candidate_problems"][key]))
    if c["lost_pending"]:
        key = next(iter(c["lost_pending"]))
        print("Lost records:", key, c["lost_pending"][key])
    if c["worse"] or c["better"]:
        example = (c["worse"] or c["better"])[0]
        key, schedule = example.split("/")
        row = fixtures.panel()[key]
        print(f"Example {key}, scheduled copy {schedule}")
        for data in (old, new):
            batch = data["batches"][example]
            print(
                "  Kept pending records",
                data["workspaces"][key]["kept"],
                "possible pairs",
                batch["pairs"],
                "route",
                batch["route"],
            )
        for idx, line in enumerate(row["view"]["pending"], start=row["view"]["cursor"] + 1):
            print(f"  {idx}  {line}")
    return {"clear": 0, "regression": 1, "incomplete": 2}[c["status"]]


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        target = getattr(args, "out", None)
        if target is not None and target.exists():
            raise FileExistsError(target)
        if args.command == "check":
            doc, results = evidence.published()
            if args.checkout:
                print(evidence.fresh(args.checkout, doc, args.workers), "native operations matched")
            for sha, result in results.items():
                summary(sha, result)
            return 0
        if args.command == "demo":
            result = evidence.sample(reverse=args.reverse)
        elif args.command == "inspect":
            result = evidence.inspect(parse(args.report.read_bytes()))
            if args.checkout:
                print(
                    evidence.fresh(args.checkout, result["evidence"], args.workers),
                    "native operations matched",
                )
        else:
            doc = evidence.collect(args.checkout, (args.base, args.candidate), args.workers)
            result = evidence.comparison(doc, args.base, args.candidate)
        if target is not None:
            save(target, result)
        return show(result)
    except (KeyError, TypeError, AttributeError, IndexError, RecursionError):
        print("impact: unsupported comparison format", file=sys.stderr)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        print("impact:", error, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
