"""Command line for the two-service maintenance study."""

from __future__ import annotations

import argparse
from pathlib import Path

from ..lab.execute import IMAGE
from . import archive, catalog, study


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="verify archived calls and worker outcomes offline")
    sub.add_parser("image", help="print the required Linux container image")
    fetch = sub.add_parser("fetch", help="populate the local wheel cache from the locked sources")
    run = sub.add_parser("rerun", help="replay the recorded calls and run all software again in Docker")
    collect = sub.add_parser("collect", help="collect raw replies using a matching local server")
    for cmd in (run, fetch, collect):
        cmd.add_argument("--cache", type=Path, default=Path("runs/wheels"))
    for cmd in (run, collect):
        cmd.add_argument("--workers", type=int, default=3)
    collect.add_argument("--label", choices=study.LOCAL, required=True)
    collect.add_argument("--weights", type=Path, required=True)
    collect.add_argument("--port", type=int, required=True)
    collect.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "image":
        print(IMAGE)
    elif args.command == "fetch":
        print(catalog.fetch(args.cache))
    elif args.command == "collect":
        study.collect(args.label, args.port, args.weights, args.out, cache=args.cache, workers=args.workers)
    else:
        data = (
            archive.check()
            if args.command == "check"
            else archive.check(rerun=True, cache=args.cache, workers=args.workers)
        )
        print("Relay", args.command, "OK", data["unique"])
        print("Strict (own / erased), day 100 (own), valid handoffs. Each out of 8.")
        for name, d in data["models"].items():
            own, erased = d["summary"]["own"], d["summary"]["erased"]
            print(name, own["strict"], erased["strict"], own["latest"], d["diagnostics"]["valid_handoffs"])


if __name__ == "__main__":
    main()
