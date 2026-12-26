"""How often does a different wording change the same maintenance decision?"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from ...incidents.catalog import CACHE
from ...incidents.study import save
from ...lab.guest import parse
from ..clarify import adapters
from . import archive, cross, pairs, table, trial


def parser():
    cli = argparse.ArgumentParser(prog="python -m upkeepbench.memory.variation", description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    plan = commands.add_parser("plan", help="check the fixed messages, order and scoring code")
    check = commands.add_parser("check", help="recompute every paired outcome from the archive")
    run = commands.add_parser("run", help="collect two wordings of every task on simulated files")
    group = run.add_mutually_exclusive_group(required=True)
    group.add_argument("--policy", choices=pairs.POLICIES)
    group.add_argument(
        "--client", type=Path, help="trusted Python adapter using the clarification protocol"
    )
    group.add_argument("--weights", type=Path, help="local GGUF served by llama-server")
    run.add_argument("--port", type=int)
    run.add_argument("--work", type=Path, help="resume a specific local model run")
    run.add_argument("--out", type=Path, required=True)
    inspect = commands.add_parser("inspect", help="check a local paired run")
    inspect.add_argument("report", type=Path)
    for cmd in (plan, check, run, inspect):
        cmd.add_argument(
            "--speakers",
            action="store_true",
            help="change one person's wording and check the other's saved value",
        )
    for cmd in (check, inspect):
        cmd.add_argument("--fresh", action="store_true", help="verify all file operations in Docker")
        cmd.add_argument("--cache", type=Path, default=CACHE)
        cmd.add_argument("--workers", type=int, choices=range(1, 9), default=1, metavar="N")
        cmd.add_argument("--csv", type=Path, help="write one matched pair per row")
    return cli


def collect(args):
    experiment = cross if args.speakers else trial
    if args.out.exists():
        raise FileExistsError(args.out)
    if args.weights is None and (args.port is not None or args.work is not None):
        raise ValueError("use --port or --work with --weights")
    actor = None
    if args.weights is not None:
        if not args.port or not 0 < args.port < 65536 or not args.weights.is_file():
            raise ValueError("use a local file and valid --port")
        work = args.work or args.out.with_suffix(args.out.suffix + ".work")
        if work.exists() and args.work is None:
            raise ValueError("use --work to explicitly resume model collection")
        actor = adapters.Local(args.port, args.weights, work / "calls", experiment.checked())
    if args.client is not None:
        if not args.client.is_file():
            raise ValueError("expected a Python file")
        actor = adapters.Client(args.client)

    def progress(done, total):
        print(f"  {done}/{total} batches", flush=True)

    doc = archive.run(policy=args.policy, actor=actor, progress=progress, experiment=experiment)
    checked = archive.inspect(doc, experiment)
    save(args.out, doc)
    return checked


def show(results):
    print("Minimum-cost outcomes per matched pair, original wording vs retelling")
    for name, trial_results in results.items():
        print(name)
        for side, row in trial_results["wording"].items():
            print(
                f"  {side:6}  both {row['both']}  original only {row['left_only']}  "
                f"retold only {row['right_only']}  neither {row['neither']}  "
                f"changed first actions {row['first_changed']}/{row['batches']}"
            )
            if "repeat" in trial_results:
                baseline = trial_results["repeat"][side]
                n = baseline["left_only"] + baseline["right_only"]
                print(
                    f"          original vs earlier sample  changed success {n}/{row['batches']}  "
                    f"changed first actions {baseline['first_changed']}/{row['batches']}"
                )


def show_speakers(results):
    print("One speaker changes wording. Measure the other person's saved value.")
    for name, outcome in results.items():
        repeat = outcome["repeat"]
        print(f"{name}  same-input changes {repeat['settings_changed']}/{repeat['same_input']}")
        for group, row in outcome["strata"].items():
            print(
                f"  {group:29}  changed {row['changed']:2}/{row['pairs']}  "
                f"new damage {row['new_damage']:2}/{row['healthy']}  "
                f"avoided {row['avoided_damage']:2}/{row['healthy']}  "
                f"both released {row['both_released']}/{row['pairs']}"
            )


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        experiment = cross if args.speakers else trial
        if args.command == "plan":
            print("Wording experiment", experiment.checked())
            return 0
        if args.command == "run":
            results, traces, store = collect(args)
        elif args.command == "inspect":
            results, traces, store = archive.inspect(parse(args.report.read_bytes()), experiment)
        else:
            results, traces, store = archive.review(experiment)
        if getattr(args, "fresh", False):
            print(store.rerun(args.cache, args.workers), "native transitions matched")
        if getattr(args, "csv", None):
            print(table.export(traces, args.csv, speakers=args.speakers), "matched pairs exported")
        print("Storage:", "recorded" if args.command == "check" else "simulated")
        if args.speakers:
            show_speakers(results)
        else:
            show(results)
        return 0
    except (TypeError, KeyError, AttributeError, IndexError, RecursionError):
        print("variation: malformed record", file=sys.stderr)
    except (ValueError, RuntimeError, subprocess.SubprocessError, OSError) as err:
        print("variation:", err, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
