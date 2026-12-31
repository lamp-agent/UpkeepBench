"""Freeze predictions, evaluate local follow-up or inspect an aggregate handoff."""

from __future__ import annotations

import argparse
import json
import secrets
from pathlib import Path

from ..intake.manifest import read
from ..intake.receipts import _write
from . import check_summary, evaluate, freeze, verify
from .records import fields, require


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    tasks = parser.add_subparsers(dest="command", required=True)
    for mode, description in (
        ("freeze", "commit predictions before collecting outcomes"),
        ("evaluate", "write an aggregate comparison from local follow-up records"),
        ("verify", "reconstruct a comparison from both local inputs"),
        ("check", "audit public arithmetic using only the receipt and summary"),
    ):
        task = tasks.add_parser(mode, help=description, description=description)
        if mode != "check":
            task.add_argument("plan", type=Path)
            task.add_argument("--opening", type=Path, required=True, help="private nonce file")
        if mode in ("evaluate", "verify"):
            task.add_argument("outcomes", type=Path)
        if mode in ("check", "verify"):
            task.add_argument("report", type=Path)
        task.add_argument("--receipt", type=Path, required=True, help="public forecast receipt")
        if mode == "evaluate":
            task.add_argument("--out", type=Path, required=True, help="new aggregate report")
    args = parser.parse_args(argv)
    try:
        if args.command == "freeze":
            nonce = secrets.token_hex(32)
            result = freeze(read(args.plan), nonce=nonce)
            require(
                args.receipt.resolve() != args.opening.resolve(),
                "use separate receipt and opening files",
            )
            require(not args.receipt.exists(), "receipt already exists")
            _write(args.opening, {"nonce": nonce}, 0o600)
            _write(args.receipt, result, 0o644)
        elif args.command == "check":
            result = check_summary(read(args.report), receipt=read(args.receipt))
        else:
            opening = read(args.opening)
            fields(opening, ("nonce",))
            options = {"receipt": read(args.receipt), "nonce": opening["nonce"]}
            plan, outcomes = read(args.plan), read(args.outcomes)
            if args.command == "evaluate":
                result = evaluate(plan, outcomes, **options)
                check_summary(result, receipt=options["receipt"])
                _write(args.out, result, 0o600)
            else:
                result = verify(plan, outcomes, report=read(args.report), **options)
        print(json.dumps({k: result[k] for k in ("schema", "kind", "sha256", "events", "roots")}))
    except OSError:
        parser.error("cannot read an input or create a new output")
    except ValueError as exc:
        parser.error(str(exc))
    except (KeyError, TypeError, OverflowError, RecursionError):
        parser.error("invalid validation record")


if __name__ == "__main__":
    main()
