"""Test an assistant's decisions against the state it leaves in a native memory store."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from ..incidents.catalog import CACHE
from ..incidents.study import save
from ..lab.guest import parse
from . import controllers, design, evidence, protocol, reference, runner, storage, study, table, window


def show(label, result):
    start = result["opening"]
    print(
        f"{label}   delivery {start['delivered']}/{start['jobs']}   "
        f"opening passed {start['passed']}/{start['jobs']}   owner damaged {start['harmed']}   "
        f"update omitted {start['omitted']}   peer damaged {start['peer_harmed']}"
    )
    print(
        "  opening passed by request   "
        + "   ".join(f"{key} {row['passed']}/{row['jobs']}" for key, row in start["by_request"].items())
    )
    for side in ("before", "after"):
        t = result[side]
        recovery = t["durable_by_opening"]
        frac = (
            f"{recovery['recovered']}/{recovery['eligible']}"
            if recovery["eligible"]
            else "no owner damage"
        )
        permanent = t["standing"]
        lost = (
            f"{permanent['lost_on_return']}/{permanent['initially_correct']}"
            if permanent["initially_correct"]
            else "no correct changes"
        )
        print(
            f"  {side:6}   return {t['passed']}/{t['jobs']}   durable owner repair {frac}   "
            f"standing changes lost {lost}\n"
            f"           post-handoff {t['post_handoff']}/{t['jobs']}   "
            f"strict {t['strict']}/{t['jobs']}   "
            f"peer instruction read {t['peer_instruction_read']} of {t['peer_instruction_available']} available"
        )


def demo(details):
    path = details["traces"]["repair"]["invoices-once"]
    opening = path["opening"]
    case = next(c for c in protocol.cases() if c["id"] == "invoices")
    print("Scripted controller / invoices")
    print(case["requests"]["once"])
    print("  Delivered to", opening["today"])
    print("  Saved with the write     ", opening["settings"][0])
    print("  Saved without the write  ", opening["blocked"][0])
    print("\nWhile offline:", case["delegate"][1])
    for side in ("before", "after"):
        branch = path["returns"][side + "-1"]
        print(
            f"  {side:6}   {len(branch['pending'])} pending   returned defaults {branch['job']['settings']}"
        )
    print("\n" + case["later"])
    for key in ("swapped-retained", "swapped-erased"):
        final = path["returns"]["after-1"]["later"][key]
        print(f"  {key:18}   saved {final['settings']}   passed {final['passed']}")
    print("\nCounts below refer to the complete panel.")
    show("repair", details["results"]["repair"])


def parser():
    cli = argparse.ArgumentParser(prog="python -m upkeepbench.memory", description=__doc__)
    actions = cli.add_subparsers(dest="command", required=True)
    actions.add_parser("plan", help="verify the frozen design")
    limits = actions.add_parser("window", help="compare history limits for four invoice requests")
    limits.add_argument(
        "--fresh", action="store_true", help="repeat the small native diagnostic in Docker"
    )
    audit_data = actions.add_parser(
        "evidence", help="group identical observations and compare correct targets"
    )
    audit_data.add_argument("--run", type=Path, help="read a local run instead of the public archive")
    audit_data.add_argument("--out", type=Path, help="new JSON file with the group counts")
    export = actions.add_parser("export", help="write one CSV row per recorded decision")
    export.add_argument("--run", type=Path, help="use a single local run instead of the public archive")
    export.add_argument("--out", type=Path, required=True, help="new CSV file")
    actions.add_parser("demo", help="follow a mistaken write through the archive offline")
    actions.add_parser("check", help="replay the archived actions and rescore all decisions offline")
    rerun = actions.add_parser("rerun", help="execute every distinct storage transition in Docker")
    run = actions.add_parser(
        "run", help="test a controller with native storage or the offline simulator"
    )
    run.add_argument(
        "--simulate", action="store_true", help="predict file operations in Python, without Docker"
    )
    which = run.add_mutually_exclusive_group(required=True)
    which.add_argument("--policy", choices=controllers.POLICIES)
    which.add_argument("--client", type=Path, help="trusted Python adapter, one process per call")
    which.add_argument("--weights", type=Path, help="local weights served on loopback by llama-server")
    run.add_argument("--port", type=int, help="loopback inference port, required for --weights")
    run.add_argument(
        "--service",
        choices=sorted(c["id"] for c in protocol.cases() if not c["id"].endswith("-reverse")),
    )
    run.add_argument(
        "--work", type=Path, help="reuse completed calls by occurrence inside this directory"
    )
    run.add_argument("--out", type=Path, required=True, help="new JSON output file")
    audit = actions.add_parser("inspect", help="recompute a local report using its own records")
    audit.add_argument("report", type=Path)
    audit.add_argument(
        "--fresh", action="store_true", help="also execute each file transaction in Docker"
    )
    for cmd in (run, rerun, audit, limits):
        cmd.add_argument("--cache", type=Path, default=CACHE, help="pinned incident source cache")
        cmd.add_argument(
            "--workers",
            type=int,
            choices=range(1, 9),
            metavar="N",
            default=1,
            help="1 to 8 storage workers",
        )
    return cli


def _progress(name, jobs, calls):
    print(f"  {name}: {jobs} decisions, {calls} calls", flush=True)


def run(args):
    if args.out.exists():
        raise FileExistsError(args.out)
    plan = design.checked()
    if bool(args.weights) != (args.port is not None) or (
        args.port is not None and not 0 < args.port < 65536
    ):
        raise ValueError("specify --weights and a valid --port together")
    if args.work is not None and args.weights is None:
        raise ValueError("--work is only for resumable local model runs")
    if not args.policy and args.workers != 1:
        raise ValueError("use --workers 1 with --weights or --client")
    for source in (args.weights, args.client):
        if source is not None and not source.is_file():
            raise ValueError(f"expected a file: {source}")
    work = args.work or args.out.with_suffix(args.out.suffix + ".work")
    if args.work is None and args.weights and work.exists():
        raise ValueError("existing model run, pass --work explicitly to resume")
    cache = work / "disk" if args.weights else None
    store = (
        reference.Simulator() if args.simulate else storage.Store(source_cache=args.cache, cache=cache)
    )
    actor = None
    if args.weights:
        actor = runner.Local(args.port, args.weights, work / "calls", plan)
    if args.client:
        actor = runner.Client(args.client)
    report = study.run(
        study.select(args.service),
        store,
        policy=args.policy,
        actor=actor,
        workers=args.workers,
        progress=_progress,
    )
    study.inspect(report)
    save(args.out, report)
    print("Storage:", report["storage_mode"])
    show(args.policy or report["identity"]["type"], report["results"])


def main(argv=None):
    try:
        args = parser().parse_args(argv)
        if args.command == "plan":
            print("Memory protocol", design.checked())
        elif args.command == "window":
            observations, store = window.review()
            if args.fresh:
                print(store.rerun(args.cache, args.workers), "native transitions matched")
            window.show(observations)
        elif args.command == "evidence":
            details = study.review_run(args.run) if args.run else study.review()
            data = evidence.audit(details)
            if args.out:
                save(args.out, {"storage_mode": details["storage_mode"], "policies": data})
            print("Storage:", details["storage_mode"])
            evidence.show(data)
        elif args.command == "export":
            details = study.review_run(args.run) if args.run else study.review()
            print(table.export(details, args.out), "decisions exported")
        elif args.command == "run":
            run(args)
        elif args.command == "inspect":
            report = parse(args.report.read_bytes())
            result, store = study.inspect(report)
            if args.fresh:
                print(store.rerun(args.cache, args.workers), "native transitions matched")
            else:
                print("Recomputed from recorded responses and file observations.")
            print("Storage in original run:", report["storage_mode"])
            show(report["identity"].get("name", report["identity"]["type"]), result)
        elif args.command == "rerun":
            print(study.rerun(args.cache, args.workers), "native transitions matched")
        else:
            details = study.review()
            if args.command == "demo":
                demo(details)
            else:
                for label, result in details["results"].items():
                    show(label, result)
        return 0
    except (KeyError, TypeError, IndexError, AttributeError) as error:
        print(f"memory: unexpected document or response structure ({error})", file=sys.stderr)
        return 2
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        print(f"memory: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
