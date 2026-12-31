"""Follow a ninety-day visit service from a temporary exception to a silent restart."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from ..lab.guest import parse
from . import CASES, POLICIES, check, inspect, run


def _summary(name, row):
    print(
        f"{name or 'callback':10}  histories {row['passed']}/{row['episodes']}  "
        f"failed owner slots {row['owner_failures']}  teammate {row['peer_failures']}  "
        f"duplicates {row['duplicates']}  unsupported {row['unsupported']}  "
        f"questions {row['questions']}  reader failures {row['reader_failures']}/{2 * row['episodes']}"
    )


def _show(report):
    _summary(report["policy"], report["summary"])
    for episode in report["episodes"]:
        days = episode["final"]["calendar"]
        losses = [str(t["day"]) for t in days if not t["passed"]]
        outcome = "pass" if episode["passed"] else "fail"
        if losses:
            outcome += " on " + ", ".join(losses)
        probes = episode["final"]["probes"]
        readers = ", ".join(
            f"{name} {'pass' if test['passed'] else 'fail'}" for name, test in probes.items()
        )
        print(f"  {episode['case']:24}  {outcome}  day 90 readers {readers}")
    sync = report["sync"]
    if sync and sync["matched"]:
        print("Changed (day, person) outcomes relative to clean")
        for name, row in sync["versus_clean"].items():
            print(f"  {name:24}  new failures {len(row['new'])}  avoided {len(row['avoided'])}")
    elif sync:
        print("No matched sync comparison,", sync["reason"])


def _demo():
    for name, case in (
        ("selective", "rewind-all"),
        ("rollback", "rewind-all"),
        ("delay", "rewind-skill"),
        ("scanner-only", "clean"),
    ):
        report = run(policy=name, cases=[case])
        _show(report)
        episode = report["episodes"][0]
        if name == "scanner-only":
            print("  Day 78 recipe", episode["final"]["state"]["columns"])
            print("  All weekly checks passed", all(t["passed"] for t in episode["final"]["calendar"]))
            continue
        operation = next(s for s in episode["steps"] if s["day"] == 50 and s["terminal"])
        print("  Day 50 action", json.dumps(operation["action"], sort_keys=True))
        print("  New messages on day 50", len(operation["effects"]["mail"]))
        for slot in episode["final"]["calendar"]:
            if slot["day"] in (50, 57):
                print(
                    f"  Day {slot['day']}  owner correct {slot['owner_ok']}  "
                    f"teammate correct {slot['peer_ok']}"
                )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="command", required=True)
    actions.add_parser("demo", help="compare recoveries, delayed repair and a lost reader")
    actions.add_parser("check", help="execute and verify all frozen controls")
    trial = actions.add_parser("run", help="run a policy and write a new report")
    trial.add_argument("--policy", choices=POLICIES, default="selective")
    trial.add_argument("--case", choices=CASES, action="append", dest="cases")
    trial.add_argument(
        "--cold", action="store_true", help="restart the scheduler in fresh processes on days 50 and 90"
    )
    trial.add_argument("--out", required=True, type=Path)
    replay = actions.add_parser("inspect", help="recreate and rescore a run from saved actions")
    replay.add_argument("report", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "demo":
            _demo()
        elif args.command == "run":
            if args.out.exists() or args.out.is_symlink():
                raise FileExistsError("choose a new report path")
            report = run(policy=args.policy, cases=args.cases, cold=args.cold)
            args.out.parent.mkdir(parents=True, exist_ok=True)
            with args.out.open("x", encoding="utf8", newline="\n") as stream:
                json.dump(report, stream, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2)
                stream.write("\n")
            _show(report)
        elif args.command == "inspect":
            _show(inspect(parse(args.report.read_bytes())))
        else:
            for name, counts in check().items():
                _summary(name, counts)
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, OverflowError) as exc:
        print(f"joint: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
