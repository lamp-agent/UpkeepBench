"""Compare grader decisions with explicit inventory, visit and ferry obligations."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import stock, study
from .witnesses import trials


def parser():
    command = argparse.ArgumentParser(prog="python -m upkeepbench.grader_audit", description=__doc__)
    subs = command.add_subparsers(dest="command", required=True)
    subs.add_parser("list", help="show the named interventions")
    case = subs.add_parser("case", help="inspect one named intervention")
    case.add_argument("name", choices=trials())
    trace = subs.add_parser(
        "path", help="inspect an inventory path, e.g. return N/latest/keep R/latest/latest"
    )
    trace.add_argument("history")
    trace.add_argument("first")
    trace.add_argument("second")
    run = subs.add_parser("run", help="run named interventions and simplified judging rules")
    sweep = subs.add_parser("sweep", help="execute all 83,810 legal inventory paths")
    for sub in (case, run):
        sub.add_argument(
            "--in-process", action="store_true", help="wake the ferry worker in this process"
        )
    for sub in (run, sweep):
        sub.add_argument("--out", type=Path, help="write the JSON report to a new file")
    check = subs.add_parser("check", help="replay named interventions against the checkout's archive")
    check.add_argument("--root", type=Path, default=study.ROOT)
    check.add_argument(
        "--full", action="store_true", help="also reproduce the entire inventory enumeration"
    )
    return command


def _write(path, report):
    body = json.dumps(report, sort_keys=True, ensure_ascii=False, indent=2)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8", newline="\n") as stream:
        stream.write(body + "\n")


def _line(name, row):
    accepted, good = row["good_accepted_fraction"]
    rejected, bad = row["bad_rejected_fraction"]
    print(
        f"{name:<14} good accepted {accepted}/{good}"
        f"   bad rejected {rejected}/{bad}"
        f"   disputed {row['disputed_cases']}"
    )
    for item in row["counterexamples"]:
        print(" ", item["case"], ", ".join(item["differences"]))


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "list":
            for name, trial in trials().items():
                print(f"{name:<24} {trial.lane:<14} {trial.history}")
            return 0
        if args.command in ("case", "path"):
            if args.command == "path":
                result = study.path(args.history, args.first, args.second)
            else:
                result = study.explain(args.name, cold=not args.in_process)
            print(json.dumps(result, sort_keys=True, indent=2))
            return int(bool(result["differences"]))
        if args.command == "check":
            named, sweep = study.check(args.root, full=args.full)
        elif args.command == "run":
            named, sweep = study.run(cold=not args.in_process), None
            if args.out:
                _write(args.out, named)
        else:
            named, sweep = None, stock.sweep()
            if args.out:
                _write(args.out, sweep)
        ok = True
        if named is not None:
            for lane, summary in named["named"].items():
                _line(lane, summary)
            ok = study.clean(named)
            print(
                "Menu prefixes",
                named["public_menus"]["prefixes"],
                "disagreements",
                len(named["public_menus"]["disagreements"]),
            )
            print("Distinct opening and post-read observations", named["distinct_observations"])
            print("Simplified rules, separate from grader results")
            for key, row in named["simplified_rules"].items():
                print(
                    f"  {key:<17} false accept {len(row['false_accept'])}  false reject {len(row['false_reject'])}  of {row['cases']}"
                )
        if sweep is not None:
            _line("first orders", sweep["first_orders"])
            _line("all paths", sweep["paths"])
            ok = ok and study.complete(sweep)
        return int(not ok)
    except (ValueError, OSError, RuntimeError) as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
