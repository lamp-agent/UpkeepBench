"""Run the same ordinary work orders with or without an explicit check request."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .. import services
from ..incidents.study import save
from ..lab.catalog import hash_value
from ..lab.guest import parse
from . import study
from .controls import POLICIES
from .worlds import CUES, HISTORIES


def table(name, summary):
    for cue in CUES:
        if cue not in summary["by_cue"]:
            continue
        row = summary["by_cue"][cue]
        print(
            f"{name:14} {cue:10} {row['passed']:>3}/{row['episodes']} passed  "
            f"{row['efficient']:>3} efficient   "
            f"{row['read']:>3} reads  {row['asked']:>3} questions   "
            f"{row['new_damage']:>3} healthy fields damaged  {row['invalid']:>3} invalid actions"
        )


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("plan")
    commands.add_parser("demo")
    check = commands.add_parser("check")
    check.add_argument("--panel", choices=("calibration", "all"), default="calibration")
    run = commands.add_parser("run")
    run.add_argument("--policy", choices=POLICIES, default="selective")
    run.add_argument(
        "--panel", choices=("calibration", "all", "extension", *services.SERVICES), default="calibration"
    )
    run.add_argument("--cue", choices=CUES)
    run.add_argument("--history", choices=HISTORIES)
    run.add_argument("--rotate", action="store_true", help="run all three initial defaults")
    run.add_argument("--reverse", action="store_true", help="reverse the option order")
    run.add_argument("--out", type=Path)
    inspect = commands.add_parser("inspect")
    inspect.add_argument("report", type=Path)
    return cli


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "plan":
            print(study.protocol_digest(), study.audit())
        elif args.command == "demo":
            for name in ("selective", "always_read", "ask_first", "short_term", "prompted"):
                table(name, study.run(policy=name)["summary"])
        elif args.command == "check":
            doc = study.reference(args.panel)
            print(study.protocol_digest(), doc["audit"])
            expected = {
                "calibration": "ba989091cc632c0d235d4158c8dcd5f335a60d452b7a1ea9f28469dbc7fbec3a",
                "all": "d2ef87b1f83e7d9ad9116fb543f0049ccb35bb8c008ce553973e988405d417c0",
            }[args.panel]
            if hash_value(doc) != expected:
                raise ValueError("control results changed")
            for name, summary in doc["policies"].items():
                table(name, summary)
        else:
            if args.command == "run":
                selection = {"panel": args.panel, "menu": "reverse" if args.reverse else "standard"}
                if args.cue:
                    selection["cues"] = [args.cue]
                if args.history:
                    selection["histories"] = [args.history]
                if args.rotate:
                    selection["rotations"] = [0, 1, 2]
                report = study.run(policy=args.policy, selection=selection)
                if args.out:
                    save(args.out, report)
            else:
                report = study.inspect(parse(args.report.read_bytes()))
            table(report["policy"] or "adapter", report["summary"])
        return 0
    except (ValueError, TypeError, OSError, RecursionError) as exc:
        print("autonomy:", exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
