"""Check four filings of each invoice trajectory and count model usage only once."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ..incidents.study import save
from ..lab.guest import canonical, parse
from . import transfer


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="python -m upkeepbench.native", description=__doc__
    )
    commands = parser.add_subparsers(dest="command", required=True)
    controls = commands.add_parser("check", help="match the three packaged controls")
    compare = commands.add_parser("inspect", help="match one set of four local runs")
    compare.add_argument(
        "folder", type=Path, help="nanobot, agents_sdk, hermes and openclaw JSON files"
    )
    for item in (controls, compare):
        args = item.add_mutually_exclusive_group()
        args.add_argument("--out", type=Path)
        args.add_argument("--expect", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "check":
            bundle = transfer.controls()
        else:
            result = transfer.read(args.folder)
            bundle = {result["provider"]["name"]: result}
        if args.expect and canonical(parse(args.expect.read_bytes())) != canonical(
            bundle
        ):
            raise ValueError("the recorded summary differs from the four runners")
        if args.out:
            save(args.out, bundle)
        for name, result in bundle.items():
            c = result["counts"]
            print(
                f"{name}: 4 runners, {c['turns']} matched turns, "
                f"{c['provider_calls']} decisions, {c['tool_calls']} file operations per runner, "
                f"openings {c['opening_delivery']}/2, complete paths {c['passed']}/4, "
                f"next session owner {c['fresh_owner']}/4 and peer {c['fresh_peer']}/4"
            )
        return 0
    except (
        OSError,
        ValueError,
        KeyError,
        RuntimeError,
        IndexError,
        TypeError,
        RecursionError,
    ) as exc:
        print(f"native: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
