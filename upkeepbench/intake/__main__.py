"""Check submitted metadata and keep connected cases in one split."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .manifest import fingerprint
from .plan import eligible, inspect, summary
from .receipts import Conflict, commit, save_plan, verify


def parser():
    tool = argparse.ArgumentParser(prog="python -m upkeepbench.intake", description=__doc__)
    commands = tool.add_subparsers(dest="command", required=True)
    digest = commands.add_parser("fingerprint", help="get the SHA-256 of one material file")
    digest.add_argument("file", type=Path)
    check = commands.add_parser("check", help="check material, declarations and connected groups")
    seal = commands.add_parser("commit", help="save a local opening and a public commitment")
    compare = commands.add_parser(
        "verify", help="recompute the receipt using the retained local opening"
    )
    for cmd in (check, seal, compare):
        cmd.add_argument("manifest", type=Path)
        cmd.add_argument(
            "--materials", type=Path, required=True, help="local directory of <id>.json files"
        )
        cmd.add_argument(
            "--require-candidates", action="store_true", help="reject development-only inputs"
        )
    check.add_argument(
        "--local-plan", type=Path, help="new restricted file with case identifiers and reasons"
    )
    seal.add_argument("--out", type=Path, required=True, help="new public receipt file")
    seal.add_argument("--opening", type=Path, required=True, help="new local opening file, keep offline")
    compare.add_argument("--receipt", type=Path, required=True, help="public receipt saved in advance")
    compare.add_argument("--opening", type=Path, required=True, help="original local opening file")
    return tool


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "fingerprint":
            print(fingerprint(args.file))
            return 0
        if args.command == "check":
            manifest, groups = inspect(args.manifest, args.materials)
            if args.local_plan:
                save_plan(args.local_plan, args.materials, groups)
            print(json.dumps(summary(manifest, groups), indent=2, sort_keys=True))
            if not eligible(groups, args.require_candidates):
                raise Conflict("blocked groups or no required candidates")
        elif args.command == "commit":
            report = commit(
                args.manifest,
                args.materials,
                out=args.out,
                opening=args.opening,
                require_candidates=args.require_candidates,
            )
            print(json.dumps(report, indent=2, sort_keys=True))
        else:
            report = verify(
                args.manifest,
                args.materials,
                receipt=args.receipt,
                opening=args.opening,
                require_candidates=args.require_candidates,
            )
            print("Inventory matches the retained receipt", report["sha256"])
        return 0
    except Conflict as err:
        print("intake:", err, file=sys.stderr)
        return 1
    except (OSError, UnicodeError, RecursionError):
        print("intake: check the local files, paths and permissions", file=sys.stderr)
    except ValueError as err:
        print("intake:", err, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
