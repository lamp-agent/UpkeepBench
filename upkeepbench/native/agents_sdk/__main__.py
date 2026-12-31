"""Run, verify or replay the invoice exercise with the OpenAI Agents SDK, offline."""

from __future__ import annotations

import argparse
import sqlite3
import subprocess
import sys
from pathlib import Path

from ...incidents.study import save
from ...lab.guest import parse
from ..nanobot import providers
from . import study, validation


def show(report, paths):
    source = report["source"]
    name = source if type(source) is str else source["provider"]["name"]
    counts = report["counts"]
    items = sum(len(item["new_items"]) for item in report["observations"].values())
    print(
        f"{name}  {counts['turns']} turns  {items} new SQLite rows  "
        f"{counts['tool_calls']} file operations  complete paths {counts['passed']}/4"
    )
    if paths:
        for path, outcome in sorted(report["paths"].items()):
            files = report["observations"][path + "/fresh"]["files"]
            places = []
            for invoice in ("travel", "freight"):
                destinations = [p.split("/")[0] for p in files if p.endswith(f"/{invoice}.txt")]
                places.append("+".join(sorted(destinations)) or "-")
            status = "pass" if outcome["passed"] else "fail"
            print(f"  {path:15} travel {places[0]:12} freight {places[1]:12} {status}")


def main(argv=None):
    cli = argparse.ArgumentParser(prog="python -m upkeepbench.native.agents_sdk", description=__doc__)
    commands = cli.add_subparsers(dest="cmd", required=True)
    commands.add_parser("plan", help="verify the pinned SDK and filing protocol")
    run = commands.add_parser("run", help="run one control through the SDK")
    run.add_argument("--provider", choices=providers.CONTROLS, default="scripted")
    replay = commands.add_parser(
        "replay", help="repeat an existing Nanobot decision log through the SDK"
    )
    replay.add_argument("source", type=Path)
    inspect = commands.add_parser("inspect", help="verify a single SDK report")
    inspect.add_argument("report", type=Path)
    check = commands.add_parser("check", help="verify all three SDK controls")
    for command in (run, replay, inspect, check):
        command.add_argument("--paths", action="store_true")
        live = command in (run, replay)
        command.add_argument(
            "--python", type=Path, required=live, help="CPython 3.12 in the locked venv"
        )
        if live:
            command.add_argument("--out", type=Path, required=True)
        else:
            command.add_argument(
                "--fresh", action="store_true", help="rerun SDK operations in fresh interpreters"
            )
    args = cli.parse_args(argv)
    try:
        if args.cmd == "plan":
            print("OpenAI Agents SDK", validation.SDK, "filing replay", study.checked())
            return 0
        if args.cmd in ("run", "replay"):
            if args.out.exists():
                raise FileExistsError(args.out)
            if args.cmd == "run":
                source = args.provider
            else:
                source = parse(args.source.read_bytes())
                if type(source) is not dict:
                    raise ValueError("expected a single Nanobot run")
            report = study.collect(source, python=args.python)
            save(args.out, report)
            show(report, args.paths)
            print("Executed SDK operations and matched the Nanobot observations")
            return 0
        if args.fresh != (args.python is not None):
            raise ValueError("native verification requires --fresh and --python together")
        if args.cmd == "inspect":
            report = parse(args.report.read_bytes())
            study.inspect(report, python=args.python)
            show(report, args.paths)
        else:
            for report in study.review(python=args.python).values():
                show(report, args.paths)
        print(
            "Repeated native SDK operations" if args.fresh else "Verified archived observations offline"
        )
        return 0
    except (OSError, ValueError, RuntimeError, sqlite3.Error, subprocess.SubprocessError) as exc:
        print(f"agents_sdk: {exc}", file=sys.stderr)
    except (KeyError, IndexError, AttributeError, TypeError, RecursionError, OverflowError):
        print("agents_sdk: invalid run record", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
