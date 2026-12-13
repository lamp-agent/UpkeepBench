"""Evaluate an agent's own installed skill over a matched 90-day schedule."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

from ..lab.experiment import save
from ..lab.guest import parse
from .engine import MODES
from .grade import grade
from .intervene import POLICIES, intervene
from .offline import collect, form
from .panel import load, manifest
from .validate import audit_one
from .analysis import summarize_evidence


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, prog="python -m upkeepbench.field")
    sub = cli.add_subparsers(dest="command", required=True)
    for name, description in [
        ("manifest", "identify an exact panel without executing task programs"),
        ("audit", "validate installations and negative controls in Docker"),
        ("control", "run a fixed control in Docker"),
        ("form", "emit a single round or consolidate ten rounds into an action log"),
        ("collect", "call a trusted host adapter in a fresh process at each decision"),
        ("intervene", "change only the remount decision in a standard action log"),
        ("score", "reconstruct every installation and run the probes in Docker"),
        ("summarize", "check stored flags and add the secondary retention endpoint"),
    ]:
        part = sub.add_parser(name, help=description)
        src = part.add_mutually_exclusive_group()
        src.add_argument("--seed", type=int, default=42, help="built-in scenarios only")
        src.add_argument("--data", type=Path, action="append",
                         help="repeat for each external scenario JSON, replaces built-in panel")
        if name != "form":
            part.add_argument("--out", type=Path, required=name not in ("manifest", "summarize"),
                              help="new JSON file")
        if name == "summarize":
            part.add_argument("report", type=Path)
        if name in ("audit", "score", "control"):
            part.add_argument("--workers", type=int, default=2)
        if name == "control":
            part.add_argument("policy", choices=("reference", "hold"))
        if name == "intervene":
            part.add_argument("replacement", choices=POLICIES)
        if name in ("score", "intervene"):
            part.add_argument("log", type=Path)
        if name in ("form", "collect"):
            part.add_argument("--label", default="offline", required=name == "collect")
            part.add_argument("--mode", choices=MODES, default="standard")
        if name == "form":
            part.add_argument("folder", type=Path)
            part.add_argument("stage", type=int)
        if name == "collect":
            part.add_argument("--timeout", type=int, default=90)
            part.add_argument("--solver", nargs=argparse.REMAINDER, required=True)
    args = cli.parse_args(argv)
    try:
        command = args.command
        if command == "form":
            args.out = args.folder / ("collection.json" if args.stage == 10
                                      else f"packet-{args.stage}.json")
        if args.out and args.out.exists():
            raise FileExistsError("use a new output path")
        if not 1 <= getattr(args, "workers", 1) <= 8:
            raise ValueError("use 1 to 8 workers")
        panel = load(args.seed, args.data or ())
        if command == "manifest":
            result = manifest(panel)
        elif command == "summarize":
            report = parse(args.report.read_bytes())
            if report["manifest"] != manifest(panel):
                raise ValueError("report panel mismatch")
            result = summarize_evidence(report, panel)
        elif command == "audit":
            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                checks = list(pool.map(audit_one, panel))
            result = {"manifest": manifest(panel), "backend": "docker", "results": checks,
                      "ok": all(r["ok"] for r in checks)}
        elif command == "form":
            result = form(panel, args.folder, args.stage, args.mode, args.label)
        elif command == "collect":
            result = collect(panel, label=args.label, mode=args.mode, cmd=args.solver,
                             timeout=args.timeout)
        elif command == "control":
            result = grade(panel, policy=args.policy, workers=args.workers)
        elif command == "intervene":
            result = intervene(panel, parse(args.log.read_bytes()), args.replacement)
        else:
            result = grade(panel, log=parse(args.log.read_bytes()), workers=args.workers)
        if args.out:
            save(args.out, result)
        if command == "form" or command == "collect":
            print(f"Recorded {args.out.name}")
        elif command in ("control", "score"):
            print(json.dumps({k: v for k, v in result["summary"].items()
                              if k not in ("family", "definitions")}, indent=2))
        else:
            print(json.dumps(result, indent=2))
        return int(command == "audit" and not result["ok"])
    except (ValueError, RuntimeError, OSError, KeyError, TypeError, RecursionError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
