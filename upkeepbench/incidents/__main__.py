"""Command line for the public upstream incident panel."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from . import candidate, runtime, snapshot, sources, study
from .catalog import CACHE, SIDES, canonical, parse


def parser():
    cli = argparse.ArgumentParser(prog="python -m upkeepbench.incidents", description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="verify the archive and rescore it offline")
    demo = commands.add_parser("demo", help="print one offline example from the archive")
    demo.add_argument("--id", default="nano-memory", help="select an ID from incidents list")
    commands.add_parser("list", help="list exact changes and healthy controls")
    commands.add_parser("images", help="print the two pinned Linux image pull commands")
    fetch = commands.add_parser("fetch", help="download and verify selected source files")
    replay = commands.add_parser("rerun", help="compare fresh Docker observations with the archive")
    compare = commands.add_parser("compare", help="apply frozen probes to a local Git commit in Docker")
    verify = commands.add_parser("inspect", help="rescore a saved candidate report without running code")
    follow = commands.add_parser("snapshot", help="verify portability at a later commit per project")
    follow.add_argument("action", nargs="?", default="check", choices=("check", "fetch", "rerun"))
    for group in (fetch, replay, compare):
        group.add_argument(
            "--id",
            dest="ids",
            action="append",
            metavar="ID",
            required=group is compare,
            help="select a change, repeat to include others",
        )
    for group in (fetch, replay, follow, compare):
        group.add_argument("--cache", type=Path, default=CACHE, help="local source cache")
    for group in (replay, compare, follow):
        group.add_argument(
            "--workers", type=int, default=2, choices=range(1, 9), metavar="N", help="1 to 8"
        )
    replay.add_argument("--reverse", action="store_true", help="submit conditions in reverse order")
    fetch.add_argument(
        "--checkout", type=Path, help="use a local Git object store in place of downloading"
    )
    compare.add_argument("--checkout", type=Path, required=True, help="trusted local Git repository")
    compare.add_argument("--revision", required=True, help="full 40-character commit ID")
    compare.add_argument(
        "--adapted", action="store_true", help="apply the dependency updates from snapshot"
    )
    compare.add_argument("--out", type=Path, required=True, help="new report path")
    verify.add_argument("report", type=Path)
    return cli


def show_candidate(report):
    print(report["repo"], report["revision"])
    for name, row in report["results"].items():
        print(name)
        if row["missing_files"]:
            print("  missing files  " + ", ".join(row["missing_files"]))
        elif not row["changed_from_fixed"]:
            print("  identical inputs to the historical fix")
        for key, test in row["conditions"].items():
            evidence = report["evidence"][name]["conditions"][key]
            detail = evidence.get("incomplete") or ", ".join(test["mismatches"] or [])
            print(f"  {key:<20} {test['status']:<18} {detail}".rstrip())
    print("  ".join(f"{k}={v}" for k, v in report["counts"].items()))
    return candidate.exit_code(report)


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        items, document, record, results = study.load()
        if args.command == "demo":
            item = study.select(items, [args.id])[args.id]
            print(item.spec["repo"], "/", item.spec["title"])
            print(item.spec["fault"])
            rows = {
                (r["condition"], r["side"]): r["observed"]
                for r in record["observations"]
                if r["incident"] == item.name
            }
            for case in item.cases:
                key = case["id"]
                before, after = (rows[key, s] for s in SIDES)
                print(f"\n{case['kind'].title()} / {key}")
                fields = study.differences(case, before)
                if not fields:
                    print(f"  Both revisions match all {len(after)} expected fields.")
                for field in fields:
                    print(" ", field, canonical(before[field]), "->", canonical(after[field]))
            print("\n" + item.spec["source"])
            return 0
        if args.command == "check":
            t = results["totals"]
            print(
                f"{t['reproduced']}/{t['changes']} upstream changes reproduced in the archive "
                f"across {t['projects']} projects. {t['corrected']}/{t['incidents']} symptoms corrected, "
                f"{t['preserved']}/{t['controls']} controls preserved. {t['observations']} observations."
            )
            return 0
        if args.command == "images":
            for image in sorted(runtime.IMAGES.values()):
                print("docker pull --platform linux/amd64", image)
            return 0
        if args.command == "list":
            for name, inc in items.items():
                print(f"{name:25} {inc.spec['repo']:30} {inc.spec['title']}")
                print(
                    "  ",
                    inc.spec["source"],
                    " ",
                    ", ".join(k["id"] + " (" + k["kind"] + ")" for k in inc.cases),
                )
            return 0
        if args.command == "snapshot":
            summary = snapshot.run(items, document, args.cache, args.action, args.workers)
            for mode in ("direct", "adapted"):
                row = summary[mode]
                print(
                    mode,
                    len(row["completed"]),
                    "completed changes",
                    " ".join(f"{k}={v}" for k, v in row["counts"].items()),
                )
            seen = set(summary["direct"]["completed"]) | set(summary["adapted"]["completed"])
            print("No observation for", ", ".join(sorted(set(items) - seen)))
            return 0
        if args.command == "inspect":
            report = parse(args.report.read_bytes())
            if not isinstance(report, dict) or not isinstance(report.get("evidence"), dict):
                raise ValueError("invalid report")
            subset = study.select(items, list(report["evidence"]))
            if report.get("probes") != {k: i.identity for k, i in subset.items()}:
                _, adapted, _ = snapshot.check(items, document)
                subset = {k: adapted.get(k, i) for k, i in subset.items()}
            return show_candidate(candidate.validate(subset, document, report))
        selected = study.select(items, args.ids)
        if args.command == "fetch":
            if args.checkout and len({i.spec["repo"] for i in selected.values()}) != 1:
                raise ValueError("select changes from one repository for local import")
            for name, item in selected.items():
                lock = document["incidents"][name]["files"]
                if args.checkout:
                    sources.import_checkout(item, args.checkout, args.cache, lock)
                files = sources.materialize(item, args.cache, lock, download=not args.checkout)
                print(name, sum(len(files[side]) for side in SIDES), "verified files", flush=True)
            return 0
        if args.command == "rerun":
            count = study.replay(selected, document, record, args.cache, args.workers, args.reverse)
            print(f"{count} fresh observations matched the archive exactly.")
            return 0
        if args.out.exists():
            raise FileExistsError(f"file already exists: {args.out}")
        if args.adapted:
            spec, adapted, _ = snapshot.check(items, document)
            report = snapshot.compare(
                selected, document, spec, adapted, args.checkout, args.revision, args.cache, args.workers
            )
        else:
            report = candidate.compare(selected, document, args.checkout, args.revision, args.workers)
        study.save(args.out, report)
        return show_candidate(report)
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        print(f"incidents: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
