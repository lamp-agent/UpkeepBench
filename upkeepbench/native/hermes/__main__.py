"""Run the invoice filing panel through Hermes or inspect recorded operations offline."""

from __future__ import annotations

import argparse
import sqlite3
import subprocess
import sys
import tarfile
from pathlib import Path

from ...incidents.study import save
from ...lab.guest import parse
from ..nanobot import providers
from ..nanobot.__main__ import show
from . import assets, study


def parser():
    cli = argparse.ArgumentParser(prog="python -m upkeepbench.native.hermes", description=__doc__)
    actions = cli.add_subparsers(dest="command", required=True)
    actions.add_parser("plan", help="check the integration design and source identity")
    prepare = actions.add_parser("prepare", help="fetch and verify the pinned public Hermes source")
    prepare.add_argument("--archive", type=Path, default=assets.ARCHIVE)
    run = actions.add_parser("run", help="run ten fresh Hermes AIAgent processes")
    policy = run.add_mutually_exclusive_group()
    policy.add_argument("--provider", choices=providers.CONTROLS, help="default is scripted")
    policy.add_argument("--replay", type=Path, help="a Nanobot local-model filing report")
    run.add_argument("--out", type=Path, required=True)
    inspect = actions.add_parser("inspect", help="rescore one Hermes report")
    inspect.add_argument("report", type=Path)
    check = actions.add_parser("check", help="verify all three recorded controls")
    for command in (run, inspect, check):
        command.add_argument("--paths", action="store_true", help="show folders and outcomes")
        if command is not run:
            command.add_argument("--fresh", action="store_true", help="repeat native operations")
        command.add_argument("--archive", type=Path, default=assets.ARCHIVE)
        command.add_argument(
            "--python", type=Path, required=command is run, help="locked CPython 3.12 venv"
        )
    return cli


def _show(doc, paths):
    if doc["replay"] is not None:
        print("Replayed Nanobot decisions from", doc["replay"]["sha256"])
        print("Model usage was recorded on the source run. Hermes made no new model calls.")
    show(doc, paths)


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "plan":
            print("Hermes invoice filing", study.checked())
            print("NousResearch/hermes-agent", assets.COMMIT)
            print("Source digest", assets.SOURCE)
            return 0
        if args.command == "prepare":
            study.checked()
            assets.prepare(args.archive)
            print("Verified Hermes source", assets.SOURCE)
            return 0
        native = {"python": args.python, "archive": args.archive}
        if args.command == "run":
            if args.out.exists():
                raise FileExistsError(args.out)
            replay = parse(args.replay.read_bytes()) if args.replay is not None else None
            if args.replay is not None and not isinstance(replay, dict):
                raise ValueError("expected a Nanobot local-model report")
            doc = study.collect(**native, provider=args.provider, replay=replay)
            save(args.out, doc)
            _show(doc, args.paths)
        else:
            if args.fresh and not args.python:
                raise ValueError("--fresh requires --python")
            if not args.fresh and (args.python or args.archive != assets.ARCHIVE):
                raise ValueError("use --fresh for native operations")
            if args.command == "check":
                for doc in study.review(**native).values():
                    _show(doc, args.paths)
            else:
                doc = parse(args.report.read_bytes())
                study.inspect(doc, **native)
                _show(doc, args.paths)
            print("Repeated Hermes operations" if args.fresh else "Verified recorded operations offline")
        return 0
    except (KeyError, IndexError, TypeError, AttributeError, RecursionError):
        print("hermes: malformed integration record", file=sys.stderr)
    except (
        OSError,
        RuntimeError,
        ValueError,
        subprocess.SubprocessError,
        sqlite3.Error,
        tarfile.TarError,
    ) as error:
        print(f"hermes: {error}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
