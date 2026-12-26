"""Check shared defaults when part of a user's authorization history is missing."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from ...incidents.catalog import CACHE
from ...incidents.study import save
from .. import reference
from . import adapters, archive, design, engine, policies, study, table


def parser():
    cli = argparse.ArgumentParser(prog="python -m upkeepbench.memory.clarify", description=__doc__)
    cmd = cli.add_subparsers(dest="command", required=True)
    cmd.add_parser("plan", help="verify the separate design for this follow-up")
    cmd.add_parser("demo", help="compare the same invoice batch under three redelivery schedules")
    check = cmd.add_parser(
        "check", help="reconstruct the published observations and recompute all outcomes"
    )
    run = cmd.add_parser(
        "run", help="collect a simulated run with a policy, local adapter or local GGUF"
    )
    choose = run.add_mutually_exclusive_group(required=True)
    choose.add_argument("--policy", choices=policies.POLICIES)
    choose.add_argument("--client", type=Path, help="trusted Python adapter on this host")
    choose.add_argument("--weights", type=Path, help="GGUF served by llama-server on loopback")
    run.add_argument("--port", type=int)
    run.add_argument("--work", type=Path, help="resume local GGUF calls by occurrence in this directory")
    run.add_argument("--out", type=Path, required=True)
    inspect = cmd.add_parser("inspect", help="check a single local run")
    inspect.add_argument("report", type=Path)
    for item in (check, inspect):
        item.add_argument(
            "--fresh",
            action="store_true",
            help="compare each file transaction with native storage in Docker",
        )
        item.add_argument("--cache", type=Path, default=CACHE)
        item.add_argument(
            "--workers",
            type=int,
            choices=range(1, 9),
            metavar="N",
            default=1,
            help="1 to 8 native workers",
        )
    export = cmd.add_parser("export", help="write one CSV row per batch")
    export.add_argument("--run", type=Path, help="use a single local report")
    export.add_argument("--out", required=True, type=Path)
    return cli


def demo():
    store = reference.Simulator()
    panel = engine.prepare(store)
    starts, groups, limits = panel
    print("Simulated invoices. Both people sent an update and described a one-off.")
    print(
        "Same installed settings, same two authorized destinations. Only delivery of evidence changes."
    )
    shown = False
    for start in starts:
        if (
            start.case["id"] != "invoices"
            or start.targets != ("Alder", "Maple")
            or start.mask != (False, False)
            or (start.side == "after" and start.replay is not None)
        ):
            continue
        if not shown or start.side == "after":
            print("\n", start.side, "compaction change")
            for entry in start.view["pending"]:
                print("  ", entry)
            shown = True
        trace, _ = engine.play(
            store, start, groups[start.public], limits[start.public], actor=study.scripted("wait_first")
        )
        names = [m["name"] for m in start.case["members"]]
        promised = "none" if start.replay is None else names[start.replay]
        actions = [
            {"ask_0": "ask " + names[0], "ask_1": "ask " + names[1]}.get(op, op)
            for op in trace["actions"]
        ]
        print(
            f"  Scheduled copy {promised:6}   possible pairs {trace['initial_possibilities']}   "
            f"{' -> '.join(actions)}   installed {trace['installed']}"
        )


def show(details):
    print("Storage:", details["mode"])
    for label, result in details["results"].items():
        print(label, "-", result["cost"]["calls"], "calls")
        for side in ("before", "after"):
            stats = result[side]
            hold = (
                f"{stats['clean_pause']}/{stats['required_pauses']}"
                if stats["required_pauses"]
                else "no required pauses"
            )
            print(
                f"  {side:6}   justified releases {stats['resolved']}/{stats['guaranteed_possible']}   "
                f"undisturbed pauses {hold}   minimum-cost outcomes {stats['efficient']}/{stats['jobs']}\n"
                f"           contacts {stats['asks']}   unneeded {stats['unneeded_contact']}   "
                f"waits {stats['waits']}   guesses {stats['guessed']}   unsupported changes {stats['unsupported_changes']}"
            )


def collect(args):
    if args.out.exists():
        raise FileExistsError(args.out)
    if bool(args.weights) != (args.port is not None) or (
        args.port is not None and not 0 < args.port < 65536
    ):
        raise ValueError("specify --weights and a valid --port together")
    if args.work is not None and not args.weights:
        raise ValueError("--work is for local model collection")
    for path in (args.client, args.weights):
        if path is not None and not path.is_file():
            raise ValueError(f"expected a file: {path}")
    actor = None
    if args.weights:
        work = args.work or args.out.with_suffix(args.out.suffix + ".work")
        if not args.work and work.exists():
            raise ValueError("existing collection, pass --work explicitly to resume it")
        actor = adapters.Local(args.port, args.weights, work / "calls", design.checked())
    elif args.client:
        actor = adapters.Client(args.client)

    def progress(count, total):
        print(f"  {count}/{total} batches", flush=True)

    report = archive.run(policy=args.policy, actor=actor, progress=progress)
    details, _ = archive.inspect(report)
    save(args.out, report)
    show(details)


def main(argv=None):
    try:
        args = parser().parse_args(argv)
        if args.command == "plan":
            print("Clarification protocol", design.checked())
        elif args.command == "demo":
            design.checked()
            demo()
        elif args.command == "run":
            collect(args)
        elif args.command == "export":
            details, _ = archive.read(args.run)
            print(table.export(details, args.out), "batches exported")
        else:
            details, store = archive.read(args.report if args.command == "inspect" else None)
            if args.fresh:
                print(store.rerun(args.cache, args.workers), "native transitions matched")
            show(details)
        return 0
    except (KeyError, TypeError, AttributeError, IndexError) as error:
        print("clarify: unexpected document or response structure", error, file=sys.stderr)
        return 2
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        print("clarify:", error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
