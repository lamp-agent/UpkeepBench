"""Upgrade v0.4 controls and model replay."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..lab.guest import canonical, parse
from .audit import audit
from .collect import collect, save
from .protocol import manifest, panel
from .score import grade
from .wheels import download


def read(path):
    return parse(path.read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("manifest")
    acquire = commands.add_parser("collect")
    acquire.add_argument("--port", type=int, required=True)
    acquire.add_argument("--weights", type=Path, required=True)
    acquire.add_argument("--out", type=Path, required=True)
    for name in ("fetch", "audit", "score", "replay"):
        cmd = commands.add_parser(name)
        cmd.add_argument("--cache", type=Path, default=Path("runs/wheels"))
        if name == "fetch":
            continue
        cmd.add_argument("--workers", type=int, default=4, choices=range(1, 9))
        cmd.add_argument("--out", type=Path, required=True)
        if name == "score":
            cmd.add_argument("--answers", type=Path, required=True)
        if name == "replay":
            cmd.add_argument("--study", type=Path, default=Path("studies/upgrade-v0.4"))
        if name in ("score", "replay"):
            cmd.add_argument("--repeat-identical", action="store_true",
                             help="execute identical input batches independently")
    args = parser.parse_args()
    if args.command == "fetch":
        print(json.dumps(download(args.cache), indent=2))
        return
    jobs = panel()
    if args.command == "manifest":
        print(json.dumps(manifest(jobs), indent=2))
        return
    if args.out.exists():
        parser.error("choose a new output file")
    if args.command == "collect":
        collect(jobs, args.port, args.out, args.weights)
        return
    if args.command == "audit":
        rows = audit(args.cache, args.workers)
        save(args.out, rows)
        print("Validated", sum(r["valid"] for r in rows), "of", len(rows),
              "arms across", sum(r["checks"] for r in rows), "executions")
        if not all(r["valid"] for r in rows):
            raise SystemExit("failed fixture audit")
        return
    if args.command == "score":
        records = {"candidate": read(args.answers)}
    else:
        design = read(args.study / "design.json")
        if any(design.get(k) != v for k, v in manifest(jobs).items()):
            raise SystemExit("different study design")
        records = {k: read(args.study / (k + ".json")) for k in ("small", "large")}
        records.update({k: [j.control(k) for j in jobs] for k in ("hold", "reference")})
    result = grade(jobs, records, args.cache, args.workers,
                   deduplicate=not args.repeat_identical)
    save(args.out, result)
    print(json.dumps(result["totals"], indent=2))
    if args.command == "replay":
        if canonical(result) != canonical(read(args.study / "results.json")):
            raise SystemExit("archived and freshly graded results differ")
        print("All archived rows, including per-probe outcomes, reproduced.")


if __name__ == "__main__":
    main()
