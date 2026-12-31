"""Check a published protocol or review a private directory of aggregate receipts."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .inventory import check
from .readiness import assess, index


def main(argv=None):
    cli = argparse.ArgumentParser(
        prog="python -m upkeepbench.release", description=__doc__
    )
    commands = cli.add_subparsers(dest="operation", required=True)
    verify = commands.add_parser(
        "check", help="recompute installed and optional source digests"
    )
    status = commands.add_parser(
        "status", help="show evidence still needed for a release review"
    )
    for command in (verify, status):
        command.add_argument(
            "--source",
            type=Path,
            help="verify this source checkout or extracted archive",
        )
    status.add_argument(
        "--packet", type=Path, help="dedicated directory of aggregate receipts only"
    )
    status.add_argument(
        "--require-evidence", action="store_true", help="exit 1 if evidence is missing"
    )
    create = commands.add_parser(
        "index", help="link six checked receipts to reviewer records"
    )
    create.add_argument("--source", type=Path, required=True)
    create.add_argument("--packet", type=Path, required=True)
    create.add_argument(
        "--references",
        type=Path,
        required=True,
        help="JSON file containing four digests",
    )
    args = cli.parse_args(argv)
    try:
        if args.operation == "check":
            result = check(source=args.source)
        elif args.operation == "index":
            result = index(
                source=args.source, packet=args.packet, references=args.references
            )
        else:
            result = assess(source=args.source, packet=args.packet)
        print(json.dumps(result, sort_keys=True, indent=2))
        if (
            args.operation == "status"
            and args.require_evidence
            and not result["packet_complete"]
        ):
            return 1
        return 0
    except OSError:
        print("release: could not read a required file or directory", file=sys.stderr)
    except (RuntimeError, ValueError) as exc:
        print(f"release: {exc}", file=sys.stderr)
    except (
        TypeError,
        IndexError,
        KeyError,
        RecursionError,
        AttributeError,
        OverflowError,
    ):
        print("release: malformed package or evidence", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
