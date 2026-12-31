"""Try a visit card skill, replay a report or verify the offline controls."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ..lab.guest import parse
from . import CASES, POLICIES, audit, inspect, run


def _show(report):
    row = report["summary"]
    print(
        f"{report['policy'] or 'callback'}  whole histories {row['passed']}/{row['episodes']}  "
        f"owner previews {row['visible_ok']}/{row['decisions']}  "
        f"later misses after successful previews {row['later_failure']}  "
        f"peer card failures {row['peer_failures']}"
    )
    for history in report["episodes"]:
        print(f"  {history['case']}  {'pass' if history['passed'] else 'fail'}")
        for step in history["steps"]:
            action = step["action"]
            label = action["action"] if step["valid"] else "invalid"
            if label == "restore":
                label += " " + action["scope"]
            wrong = []
            if not all(r["owner_ok"] for r in step["receipts"]):
                wrong.append("owner")
            if not all(r["peer_ok"] for r in step["receipts"]):
                wrong.append("peer")
            if not step["passed"] and not wrong:
                wrong.append("installation")
            print(f"    Day {step['day']:2}  {label:15}  {', '.join(wrong) or 'pass'}")
        print("    Day 60  unattended       " + ("pass" if history["final"]["passed"] else "fail"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("demo", help="compare selective and whole-workspace restoration")
    collect = commands.add_parser("run", help="execute a control and write a new report")
    collect.add_argument("--policy", choices=POLICIES, default="merge")
    collect.add_argument("--case", action="append", choices=CASES, dest="cases")
    collect.add_argument("--out", required=True, type=Path)
    verify = commands.add_parser("inspect", help="execute all recorded actions again")
    verify.add_argument("report", type=Path)
    controls = commands.add_parser("check", help="verify the published controls")
    controls.add_argument(
        "--upstream", action="store_true", help="also read the archived Hermes observations"
    )
    args = parser.parse_args(argv)
    try:
        if args.command == "demo":
            for name in ("merge", "rollback"):
                _show(run(policy=name, cases=["interrupted"]))
        elif args.command == "run":
            if args.out.exists() or args.out.is_symlink():
                raise FileExistsError("choose a new output path")
            report = run(policy=args.policy, cases=args.cases)
            args.out.parent.mkdir(parents=True, exist_ok=True)
            with args.out.open("x", encoding="utf8", newline="\n") as stream:
                json.dump(report, stream, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
                stream.write("\n")
            _show(report)
        elif args.command == "inspect":
            _show(inspect(parse(args.report.read_bytes())))
        else:
            summaries = audit.check()
            print("policy        whole  previews  later misses  peer failures")
            for name, row in summaries.items():
                print(
                    f"{name:12}  {row['passed']}/{row['episodes']}    "
                    f"{row['visible_ok']:2}/{row['decisions']}     {row['later_failure']:2}           "
                    f"{row['peer_failures']:3}"
                )
            if args.upstream:
                print(json.dumps(audit.upstream(), indent=2))
        return 0
    except (OSError, ValueError, RuntimeError, OverflowError) as exc:
        print(f"visits: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
