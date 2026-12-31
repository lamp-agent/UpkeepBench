"""Replay invoice filing with pinned OpenClaw modules and a scripted backend."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from ...incidents.study import save
from ...lab.guest import parse
from ..nanobot import providers
from . import runtime, study


def show(report, paths):
    source = study.resolve(report["source"])
    counts = report["counts"]
    print(
        f"{source['provider']['name']}  {counts['passed']}/4 paths, {counts['turns']} turns, "
        f"{counts['provider_calls']} paired requests, {counts['tool_calls']} file operations"
    )
    if paths:
        for name, outcome in sorted(report["paths"].items()):
            files = source["turns"][name + "/fresh"]["files"]
            status = "pass" if outcome["passed"] else "fail"
            locations = ", ".join(sorted(k for k in files if k.endswith(".txt")))
            print(f"  {name:16} {status}  {locations}")


def main(argv=None):
    cli = argparse.ArgumentParser(prog="python -m upkeepbench.native.openclaw", description=__doc__)
    actions = cli.add_subparsers(dest="cmd", required=True)
    actions.add_parser("plan", help="verify source and replay identities")
    fetch = actions.add_parser("fetch", help="download only the pinned upstream files")
    run = actions.add_parser("run", help="repeat one control in ten fresh processes")
    run.add_argument("--provider", choices=providers.CONTROLS, default="scripted")
    replay = actions.add_parser("replay", help="repeat the decisions in a Nanobot report")
    replay.add_argument("source", type=Path)
    inspect = actions.add_parser("inspect", help="verify a single replay")
    inspect.add_argument("report", type=Path)
    check = actions.add_parser("check", help="verify all three archived controls")
    for action in (fetch, run, replay, inspect, check):
        action.add_argument(
            "--root", type=Path, default=runtime.DEFAULT, help="cache and work directory"
        )
        if action is not fetch:
            action.add_argument("--paths", action="store_true")
        if action in (run, replay):
            action.add_argument("--out", required=True, type=Path)
        if action in (inspect, check):
            action.add_argument("--fresh", action="store_true", help="repeat the native operations")
    args = cli.parse_args(argv)
    try:
        if args.cmd == "plan":
            print("OpenClaw filing", study.checked())
            print("Upstream", parse((runtime.ROOT / "sources.json").read_bytes())["commit"])
            return 0
        if args.cmd == "fetch":
            study.checked()
            modules = runtime.acquire(args.root, download=True)
            print(f"Verified {len(modules)} OpenClaw source files")
            return 0
        if args.cmd in ("run", "replay"):
            if args.out.exists():
                raise FileExistsError(args.out)
            if args.cmd == "run":
                source = args.provider
            else:
                source = parse(args.source.read_bytes())
                if not isinstance(source, dict):
                    raise ValueError("expected a Nanobot report")
            report = study.collect(source, root=args.root)
            save(args.out, report)
            show(report, args.paths)
            return 0
        if args.cmd == "check":
            for report in study.review(root=args.root, fresh=args.fresh).values():
                show(report, args.paths)
        else:
            report = parse(args.report.read_bytes())
            study.inspect(report, root=args.root, fresh=args.fresh)
            show(report, args.paths)
        print(
            "Repeated OpenClaw operations" if args.fresh else "Verified saved observations offline"
        )
        return 0
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"openclaw: {exc}", file=sys.stderr)
    except (KeyError, TypeError, AttributeError, RecursionError, IndexError, OverflowError):
        print("openclaw: invalid filing report", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
