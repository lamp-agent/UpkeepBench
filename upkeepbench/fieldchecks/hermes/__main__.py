"""Check the later Hermes cron writer and skill sync across process restarts."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from ...incidents.study import save
from ...lab.guest import parse
from . import CACHE, REVISION, check, verify
from .runner import acquire, rerun


def main(argv=None):
    cli = argparse.ArgumentParser(prog="python -m upkeepbench.fieldchecks.hermes", description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="verify the published observations offline")
    fetch = commands.add_parser("fetch", help="obtain only the pinned upstream files")
    repeat = commands.add_parser("rerun", help="run workers using verified, locally cached sources")
    for cmd in (fetch, repeat):
        cmd.add_argument("--cache", type=Path, default=CACHE)
    repeat.add_argument("--reverse", action="store_true", help="visit cases in the reverse order")
    repeat.add_argument("--out", type=Path, required=True)
    inspect = commands.add_parser("inspect", help="score the observations in a local report")
    inspect.add_argument("report", type=Path)
    args = cli.parse_args(argv)
    try:
        results = check()
        if args.command == "fetch":
            print(f"{len(acquire(args.cache, download=True))} files verified at {REVISION}")
            return 0
        if args.command == "rerun":
            if args.out.exists():
                raise FileExistsError(args.out)
            doc = rerun(args.cache, reverse=args.reverse)
            save(args.out, doc)
            results = verify(doc)
        if args.command == "inspect":
            results = verify(parse(args.report.read_bytes()))
        print(f"Hermes {REVISION}")
        for key in ("recurring", "once", "interval"):
            row = results["cron/" + key]
            print(f"{key:<10} {row['state']:<11} enabled={row['enabled']} next={row['has_next_run']}")
        print("All 3 job records and 5 skill histories matched after restart.")
        return 0
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError, RecursionError) as exc:
        print(f"hermes: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
