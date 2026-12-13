"""Reconcile two-user services after a cold restart and a second queued sync."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

from ..lab.guest import canonical
from ..upgrade.collect import save
from ..watch.study import read
from . import catalog, client, collect, handoff, protocol, score, study


def report(data, followup):
    for name, model in data["models"].items():
        print(name)
        for arm, a in model["arms"].items():
            print(f'  {arm}: {a["strict"]}/{a["n"]} strict, {a["both"]}/{a["pairs"]} pairs, '
                  f'{a["immediate"]} immediate, {a["delayed"]} delayed')
    print("Assisted full-history pilot", canonical(data["pilot"]["history"]))
    for name, row in followup.items():
        print(f'Exploratory typed handoff {name}: {row["strict"]}/{row["n"]} strict, '
              f'{row["both"]}/{row["pairs"]} pairs')
    print("Cold executions", canonical(data["audit"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    root = Path("studies/continuity-v0.7")
    cmd = parser.add_subparsers(dest="command", required=True)
    for name in ("manifest", "check", "replay", "exchange", "score", "collect", "handoff"):
        p = cmd.add_parser(name)
        if name in ("manifest", "check"):
            continue
        p.add_argument("--out", type=Path, required=True)
        if name == "replay":
            p.add_argument("--workers", type=int, default=4, choices=range(1, 9))
        if name == "score":
            p.add_argument("--answers", type=Path, required=True)
        if name in ("collect", "handoff"):
            p.add_argument("--label", choices=["large", "granite"], required=True)
            p.add_argument("--weights", type=Path, required=True)
            p.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    if args.command == "manifest":
        print(canonical(protocol.manifest()))
        return
    if args.command == "check":
        report(study.check(root), study.check_followup(root))
        return
    if args.out.exists() or args.out.is_symlink():
        parser.error("provide a new output path")
    if args.command == "exchange":
        save(args.out, client.interact(sys.stdin.buffer, sys.stdout.buffer))
        return
    if args.command == "score":
        records = client.verify(read(args.answers))
        table = catalog.verify(read(root / "executions.json"))
        result = score.score(records, table)
        save(args.out, result)
        print(canonical(result["arms"]))
        return
    if args.command == "collect":
        spec = read(root / "design.json")
        if canonical(spec) != canonical(collect.design()):
            raise ValueError("study definition changed")
        collect.collect(args.label, args.port, args.weights, args.out, spec)
        return
    if args.command == "handoff":
        spec = read(root / "handoff" / "design.json")
        if canonical(spec) != canonical(handoff.design(root)):
            raise ValueError("follow-up design changed")
        collect.collect(args.label, args.port, args.weights, args.out, spec, run_calls=handoff.collection)
        return
    expected = study.check(root)
    fresh = catalog.audit(workers=args.workers)
    save(args.out, fresh)
    actual = study.evaluate(root, ledger=fresh)
    if (canonical(actual) != canonical(expected)
            or canonical(fresh) != canonical(read(root / "executions.json"))):
        raise SystemExit("cold service outputs or scores differ")
    report(actual, study.check_followup(root, ledger=fresh))


if __name__ == "__main__":
    main()
