"""Which later jobs actually changed when one write was blocked?"""

from __future__ import annotations

import argparse
import csv
import subprocess
import sys
from pathlib import Path

from ..incidents.study import save
from ..lab.guest import parse
from . import source, study

EXAMPLE = "first-11-invoices-1111-after-none/Quinn"
RESULTS = source.ROOT / "results.json"
AUDIT_DIGEST = "e5a313e6977471fd02bdbd84169282119cdbffe33534a57dac98ebf2a181ea23"


def comparison(name, policy, *, cold=True):
    report = study.run(policy=policy, cohort={"origin": name}, cold=cold)
    return report["summary"]


def audit():
    return {
        "protocol": source.digest(),
        "cohort": study.DEFAULTS,
        "runs": {
            name: {policy: comparison(name, policy) for policy in study.POLICIES}
            for name in source.ACTORS
        },
    }


def show(report):
    row = report["summary"]
    print(f"{row['pairs']} field pairs, {row['jobs_per_arm']} focal jobs per arm")
    print(f"Opening damage {row['opening_damage']}   Helpful writes {row['opening_benefit']}")
    print(
        f"Jobs lost {row['lost_jobs']}   Gained {row['gained_jobs']}   Wrong in both {row['both_wrong']}"
    )
    print(f"Peer mistakes caused by maintenance in {row['peer_damaged']} applied arms")
    print(
        f"Recurrent delivery errors after supported repairs {row['recurrence']}/{row['supported_repair']}"
    )
    if row["pairs"] == 1:
        pair = report["pairs"][0]
        who = pair["start"]["person"]
        print(who, "authorized", pair["start"]["target"][who], "on all four dates")
        for a, b in zip(pair["applied"]["steps"], pair["withheld"]["steps"], strict=True):
            print(f"  Day {a['day']:2}   saved {a['after'][who]:10}   withheld {b['after'][who]:10}")


def export(report, path):
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("x", encoding="utf8", newline="") as f:
        output = None
        for case in report["pairs"]:
            s = case["start"]
            for a, b in zip(case["applied"]["steps"], case["withheld"]["steps"], strict=True):
                row = {
                    "origin": report["cohort"]["origin"],
                    "maintenance": report["policy"] or "adapter",
                    "service": s["service"],
                    "batch": s["batch"],
                    "cell": s["cell"],
                    "key": s["key"],
                    "person": s["person"],
                    "peer": s["peer"],
                    "day": a["day"],
                    "opening_damage": case["outcome"]["opening_damage"],
                    "target": a["authorized"][s["person"]],
                }
                for prefix, step in (("applied", a), ("withheld", b)):
                    row[prefix] = step["after"][s["person"]]
                    for key in (
                        "correct",
                        "peer_correct",
                        "peer_damaged",
                        "valid",
                        "automatic",
                        "supported",
                        "changes",
                    ):
                        row[prefix + "_" + key] = step[key]
                if output is None:
                    output = csv.DictWriter(f, fieldnames=list(row))
                    output.writeheader()
                output.writerow(row)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("plan")
    commands.add_parser("demo")
    check = commands.add_parser("check")
    check.add_argument("--upstream", action="store_true", help="verify the full v0.12 archive too")
    run = commands.add_parser("run")
    run.add_argument("--policy", choices=study.POLICIES, default="once")
    for key, choices in study.OPTIONS.items():
        run.add_argument("--" + key, choices=choices, default=study.DEFAULTS[key])
    run.add_argument("--case", help="one occurrence and measured user")
    run.add_argument("--out", type=Path)
    inspect = commands.add_parser("inspect")
    inspect.add_argument("file", type=Path)
    for cmd in (run, inspect):
        cmd.add_argument("--csv", type=Path)
    args = cli.parse_args(argv)
    try:
        if args.command == "demo":
            for policy in ("leave", "once", "verify", "rollback"):
                print(f"\n{policy}")
                show(study.run(policy=policy, cohort={"case": EXAMPLE}))
        elif args.command == "plan":
            source.load()
            print(source.digest())
        elif args.command == "check":
            from ..lab.catalog import hash_value

            source.load(upstream=args.upstream)
            if RESULTS.is_file() and hash_value(parse(RESULTS.read_bytes())) != AUDIT_DIGEST:
                raise ValueError("published totals changed")
            if hash_value(audit()) != AUDIT_DIGEST:
                raise ValueError("follow-up results have changed")
            print("16 comparisons reproduced from scheduled jobs and fresh SQLite stores")
        else:
            if args.command == "run":
                cohort = {k: getattr(args, k) for k in study.DEFAULTS}
                report = study.run(policy=args.policy, cohort=cohort)
                if args.out:
                    save(args.out, report)
            else:
                report = study.inspect(parse(args.file.read_bytes()))
            show(report)
            if args.csv:
                export(report, args.csv)
        return 0
    except (ValueError, TypeError, RecursionError, OSError, subprocess.SubprocessError) as exc:
        print("followup:", exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
