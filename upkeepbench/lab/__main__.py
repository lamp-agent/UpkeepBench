"""CLI for the executable workspace track."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .catalog import build
from .experiment import POLICIES, experiment, save
from .panel import export, read_submissions
from .reports import manifest, paired, load_checked
from .session import OPTIONS
from .validate import audit


def parser():
    cli = argparse.ArgumentParser(prog="python -m upkeepbench.lab", description=__doc__)
    commands = cli.add_subparsers(dest="op", required=True)

    def command(name, help_text, *, workers=False, label=False):
        sub = commands.add_parser(name, help=help_text)
        if name not in ("compare", "verify"):
            sub.add_argument("--seed", type=int, default=42)
            sub.add_argument("--split", choices=["all", "dev", "transfer"], default="all")
            if name != "export":
                sub.add_argument("--stress", action="store_true", help="also run the extended checks")
        if name != "export":
            sub.add_argument("--report", type=Path, required=workers, help="new JSON file")
        if workers:
            sub.add_argument("--workers", type=int, default=2)
        if label:
            sub.add_argument("--label", required=True, help="model and adapter revision")
        if name in ("run", "control", "score"):
            sub.add_argument("--mode", choices=OPTIONS if name != "score" else OPTIONS[1:],
                             default="no_preview" if name == "score" else "standard")
        return sub

    command("manifest", "identify jobs and check counts")
    forms = command("export", "write six offline forms in a fresh directory")
    forms.add_argument("folder", type=Path)
    forms.add_argument("--no-records", action="store_true")
    command("audit", "exercise the evaluator against built-in test programs", workers=True)
    control = command("control", "run an authored control on reviewed fixtures", workers=True)
    control.add_argument("policy", choices=POLICIES)
    control.add_argument("--docker", action="store_true")
    score = command("score", "grade offline JSONL actions with Docker", workers=True, label=True)
    score.add_argument("files", type=Path, nargs="+")
    run = command("run", "invoke a trusted host adapter and grade its edits with Docker",
                  workers=True, label=True)
    run.add_argument("--timeout", type=int, default=60)
    run.add_argument("--solver", nargs=argparse.REMAINDER, required=True,
                     help="last option, command with absolute script path")
    check = command("verify", "check report consistency without executing code")
    check.add_argument("file", type=Path)
    contrast = command("compare", "paired family-level contrast, left minus right")
    contrast.add_argument("left", type=Path)
    contrast.add_argument("right", type=Path)
    return cli


def execute(args):
    if args.op == "export":
        return {"jobs": export(args.folder, args.seed, args.split, not args.no_records)}
    if args.report is not None and args.report.exists():
        raise FileExistsError(f"choose a new report path, {args.report} already exists")
    if args.op == "compare":
        return paired(args.left, args.right)
    if args.op == "verify":
        return load_checked(args.file)["summary"]
    kw = dict(seed=args.seed, split=args.split, stress=args.stress)
    if args.op == "manifest":
        return manifest(**kw)
    kw["workers"] = args.workers
    if args.op == "audit":
        return audit(**kw)
    if args.op == "control":
        return experiment(policy=args.policy, container=args.docker, mode=args.mode, **kw)
    if args.op == "score":
        actions = read_submissions(args.files, build(args.seed, args.split))
        return experiment(submissions=actions, label=args.label, mode=args.mode, **kw)
    if not args.solver:
        raise ValueError("supply an adapter command after --solver")
    return experiment(cmd=args.solver, timeout=args.timeout, label=args.label, mode=args.mode, **kw)


def main(argv=None):
    cli = parser()
    args = cli.parse_args(argv)
    try:
        result = execute(args)
        if getattr(args, "report", None):
            save(args.report, result)
        summary = result.get("summary", result)
        if "macro" in summary:
            summary = {k: summary[k] for k in ("denominators", "macro")}
        print(json.dumps(summary, indent=2, ensure_ascii=True, allow_nan=False))
        if args.op == "audit" and not result["ok"]:
            print(json.dumps(result["issues"], indent=2))
            return 1
        return 0
    except (OSError, ValueError, RuntimeError, TypeError, KeyError, RecursionError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
