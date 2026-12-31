"""Review or replay the later OpenClaw search and session interfaces."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from . import KEYWORD, SESSIONS, check, rerun, runner


def main(argv=None):
    cli = argparse.ArgumentParser(prog="python -m upkeepbench.fieldchecks.openclaw", description=__doc__)
    actions = cli.add_subparsers(dest="action", required=True)
    actions.add_parser("check", help="verify the seven recorded inputs offline")
    fetch = actions.add_parser("fetch", help="download the eight pinned TypeScript files")
    run = actions.add_parser("rerun", help="run each case with local Node and verified sources")
    for cmd in (fetch, run):
        cmd.add_argument("--cache", type=Path, default=runner.DEFAULT_CACHE)
    run.add_argument(
        "--checkout", type=Path, help="read pinned Git blobs first, using the cache for gaps"
    )
    run.add_argument("--reverse", action="store_true", help="visit cases in reverse order")
    args = cli.parse_args(argv)
    try:
        if args.action == "fetch":
            files = runner.acquire(cache=args.cache, download=True)
            print(f"Verified {len(files)} source files at {runner.manifest()['revision']}")
            return 0
        if args.action == "check":
            result = check()
        else:
            result = rerun(cache=args.cache, checkout=args.checkout, reverse=args.reverse)
        raw = result["record"]["observations"]
        engine = result["record"]["runtime"]
        query = raw[KEYWORD]["mixed-forms"]
        deleted = raw[SESSIONS]["deleted"]
        mode = "Archive" if args.action == "check" else "Fresh run"
        print(f"{mode} using Node {engine['node']} and SQLite {engine['sqlite']}")
        print(f"Body query {query['body']['rows']}, variants off {query['without_variants']['rows']}")
        print(
            f"Missing session admitted {deleted['admitted']}, full rebuild {deleted['plan']['indexAll']}"
        )
        print("2 incident inputs and 5 controls match the earlier fixed fields.")
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"OpenClaw check failed. {exc}", file=sys.stderr)
    except (AttributeError, TypeError, KeyError, IndexError, RecursionError):
        print("OpenClaw check failed. Malformed evidence.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
