"""Inspect recorded results or run the Nanobot filing exercise on a pinned source checkout."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from ...incidents.study import save
from ...lab.guest import parse
from . import assets, providers, study


def parser():
    cli = argparse.ArgumentParser(prog="python -m upkeepbench.native.nanobot", description=__doc__)
    actions = cli.add_subparsers(dest="command", required=True)
    actions.add_parser("plan", help="check the protocol and source identity")
    prepare = actions.add_parser("prepare", help="download the pinned public tokenizer")
    prepare.add_argument("--tokenizer", type=Path, default=assets.DEFAULT_TOKENIZER)
    run = actions.add_parser("run", help="start ten fresh native AgentLoop processes")
    run.add_argument("--provider", choices=(*providers.CONTROLS, "local"), default="scripted")
    run.add_argument("--port", type=int)
    run.add_argument("--weights", type=Path)
    run.add_argument("--out", type=Path, required=True)
    inspect = actions.add_parser("inspect", help="rescore one run")
    inspect.add_argument("report", type=Path)
    check = actions.add_parser("check", help="verify all three recorded controls")
    for command in (run, inspect, check):
        command.add_argument("--paths", action="store_true", help="show actual folders for each path")
        if command is not run:
            command.add_argument("--fresh", action="store_true", help="repeat native operations")
        command.add_argument(
            "--checkout", type=Path, required=command is run, help="local Nanobot git repo"
        )
        command.add_argument(
            "--python", type=Path, required=command is run, help="locked 3.12 venv Python"
        )
        command.add_argument("--tokenizer", type=Path, default=assets.DEFAULT_TOKENIZER)
    return cli


def _locations(files, invoice):
    return "+".join(sorted(k.split("/")[0] for k in files if k.endswith(f"/{invoice}.txt"))) or "-"


def show(doc, paths=False):
    row = doc["counts"]
    repairs = f"{row['repair_survived']}/{row['repair_needed']}" if row["repair_needed"] else "n/a"
    print(
        f"{doc['provider']['name']}: first orders {row['opening_delivery']}/2, "
        f"first orders with defaults {row['opening_pass']}/2, complete paths {row['passed']}/4"
    )
    print(
        f"  repairs still correct {repairs}, "
        f"peer protected {row['peer_protected']}/4, next session owner {row['fresh_owner']}/4, "
        f"peer {row['fresh_peer']}/4"
    )
    print(
        f"  {row['turns']} turns, {row['provider_calls']} decisions, {row['tool_calls']} file operations"
    )
    if paths:
        print("  path            printer      cable        travel       freight      outcome")
        for name, result in sorted(doc["paths"].items()):
            files = doc["turns"][name + "/fresh"]["files"]
            folders = [_locations(files, job) for job in ("printer", "cable", "travel", "freight")]
            note = ["pass" if result["passed"] else "fail"]
            if result["sync_helped"]:
                note.append("sync corrected Quinn")
            if result["repaired_on_return"]:
                note.append("agent corrected Quinn")
            if not result["peer_protected"]:
                note.append("overwrote Jules")
            for tag in (name.split("/")[0], name + "/resume", name + "/fresh"):
                reason = doc["turns"][tag]["stop"]
                if reason != "finish":
                    note.append(f"{tag.split('/')[-1]} {reason}")
            print(f"  {name:15} " + "".join(f"{item:13}" for item in folders) + ", ".join(note))


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "plan":
            print("Nanobot filing exercise", study.checked())
            print("HKUDS/nanobot", assets.COMMIT)
            return 0
        if args.command == "prepare":
            assets.prepare(args.tokenizer)
            print("Verified tokenizer", assets.TOKENIZER)
            return 0
        native = {"checkout": args.checkout, "python": args.python, "tokenizer": args.tokenizer}
        if args.command == "run":
            if args.out.exists():
                raise FileExistsError(args.out)
            doc = study.collect(**native, provider=args.provider, weights=args.weights, port=args.port)
            save(args.out, doc)
            show(doc, args.paths)
        else:
            if args.fresh and (not args.checkout or not args.python):
                raise ValueError("--fresh requires --checkout and --python")
            if not args.fresh and (
                args.checkout or args.python or args.tokenizer != assets.DEFAULT_TOKENIZER
            ):
                raise ValueError("use --fresh to run native operations")
            if args.command == "check":
                for doc in study.review(**native).values():
                    show(doc, args.paths)
            else:
                doc = parse(args.report.read_bytes())
                study.inspect(doc, **native)
                show(doc, args.paths)
            print("Repeated native operations" if args.fresh else "Verified recorded operations offline")
        return 0
    except (KeyError, IndexError, TypeError, AttributeError, RecursionError):
        print("nanobot: malformed record or model response", file=sys.stderr)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as err:
        print(f"nanobot: {err}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
