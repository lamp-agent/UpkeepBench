"""Replay a scheduled digest and an independent backup across a restart and a later sync."""

from __future__ import annotations

import argparse
import sqlite3
import subprocess
import sys
from pathlib import Path

from ..incidents.study import save
from ..lab.catalog import hash_value
from ..lab.guest import parse
from . import CASES, POLICIES, inspect, protocol_digest, run, verify_upstream
from .evidence import START

# Full deterministic observations and grades. Cold and in-process runs should agree.
RECEIPT = "46fdb12442d9ac7090d13f2955aaa5784ee06ae599012f8c7c6eaab1fa5a5617"


def show(result):
    summary = result["summary"]
    totals = summary["totals"]
    policy = result["policy"] or "external"
    print(
        f"{policy:12} first {totals['first_ok']}/{summary['cases']}  "
        f"whole shift {summary['passes']}/{summary['cases']}  "
        f"on time and correct once {totals['correct_once']}/{totals['expected']}  "
        f"repeated {totals['duplicates']}  misrouted {totals['misrouted']}"
    )


def demo(cold):
    case = "timer-after_index-after_rewind"
    print("Kit moved the backup from desk to field. An older sync rewound Robin's clock and index.")
    for name in ("rollback", "selective"):
        result = run(policy=name, cases=[case], cold=cold)
        show(result)
        episode = result["episodes"][0]
        print(f"  After sync: {episode['steps'][1]['action']}")
        for mail in episode["final"]["mail"]:
            t = (mail["slot_ms"] - START) // 1000
            at = (mail["issued_ms"] - START) // 1000
            body = " ".join(mail["payload"])
            print(f"  {mail['job']:6} due +{t:3}s  sent +{at:3}s  {mail['to']:5}  {body}")


def check(cold, upstream):
    if upstream:
        print(verify_upstream(), "archived component observations confirmed")
    records = {}
    for name in POLICIES:
        result = run(policy=name, cold=cold)
        show(result)
        records[name] = result["episodes"]
    if hash_value(records) != RECEIPT:
        raise ValueError("reference observations or outcomes changed")
    print("Verified", protocol_digest())


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m upkeepbench.environment", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("plan", help="show the protocol digest and the case inventory")
    preview = commands.add_parser("demo", help="trace two fixes through one shift")
    collect = commands.add_parser("run", help="record one control")
    collect.add_argument("--policy", choices=POLICIES, default="selective")
    collect.add_argument("--case", choices=CASES, action="append", dest="cases")
    collect.add_argument("--out", required=True, type=Path)
    review = commands.add_parser("inspect", help="recreate a recorded workspace and score")
    review.add_argument("report", type=Path)
    verify = commands.add_parser("check", help="verify all four controls against the reference")
    verify.add_argument(
        "--upstream", action="store_true", help="check the source checkout's incident ledger"
    )
    for command in (preview, collect, verify):
        command.add_argument(
            "--in-process", action="store_true", help="reopen files without new processes"
        )
    args = parser.parse_args(argv)
    try:
        if args.command == "plan":
            print("Protocol", protocol_digest())
            print(*CASES, sep="\n")
        elif args.command == "demo":
            demo(not args.in_process)
        elif args.command == "inspect":
            result = inspect(parse(args.report.read_bytes()))
            show(result)
        elif args.command == "run":
            if args.out.exists():
                raise FileExistsError(args.out)
            result = run(policy=args.policy, cases=args.cases, cold=not args.in_process)
            save(args.out, result)
            show(result)
        else:
            check(not args.in_process, args.upstream)
        return 0
    except (ValueError, OSError, subprocess.SubprocessError, sqlite3.Error, RecursionError) as err:
        print("environment:", err, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
