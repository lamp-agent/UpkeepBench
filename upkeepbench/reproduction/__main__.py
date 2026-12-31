"""Reproduce public controls offline and check a portable receipt."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import ReproductionError, plan, read, run, verify, write


def _show(receipt, action):
    print(action, receipt["receipt_digest"])
    print("Experiment", receipt["experiment"]["digest"])
    for name, result in receipt["results"].items():
        passed = result["passed"]
        if isinstance(passed, list):
            n = result["histories"]
            print(name, result["level"], f"{passed[0]}/{n} -> {passed[1]}/{n}")
        else:
            print(
                name,
                result["level"],
                " ".join(f"{k} {v}/{result['paths_per_control']}" for k, v in passed.items()),
            )


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # Do not echo an accidental account, path or other argument.
        self.exit(2, "Invalid arguments. Use --help for accepted options.\n")


def main(argv=None):
    cli = _Parser(prog="python -m upkeepbench.reproduction", description=__doc__)
    commands = cli.add_subparsers(dest="operation", required=True)
    commands.add_parser("plan", help="show the public controls, checks and experiment digest")
    collect = commands.add_parser("run", help="reproduce the controls and create a new receipt")
    collect.add_argument("--out", required=True, type=Path)
    collect.add_argument(
        "--witness", help="optional random code of 8-16 lowercase hex letters and digits"
    )
    check = commands.add_parser("verify", help="validate an existing receipt and rerun the controls")
    check.add_argument("receipt", type=Path)
    args = cli.parse_args(argv)
    try:
        if args.operation == "plan":
            print(json.dumps(plan(), sort_keys=True, indent=2))
        elif args.operation == "run":
            if args.out.exists() or args.out.is_symlink():
                raise FileExistsError
            receipt = run(witness=args.witness)
            write(args.out, receipt)
            _show(receipt, "Created")
        else:
            _show(verify(read(args.receipt)), "Verified")
        return 0
    except ReproductionError as error:
        print("Reproduction failed.", error, file=sys.stderr)
        return 1
    except FileExistsError:
        print("Choose a new receipt path.", file=sys.stderr)
    except (OSError, ValueError, TypeError, RuntimeError, RecursionError, OverflowError):
        print("Cannot read the installation or receipt, or create the output file.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
