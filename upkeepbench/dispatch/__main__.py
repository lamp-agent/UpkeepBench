"""Evaluate interactive inbox maintenance across an unattended restart."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

from ..lab.guest import canonical
from ..upgrade.collect import save
from ..watch.study import read
from . import catalog, protocol, score, study


def show(results):
    for label, values in results.items():
        a = values["own"]
        erased = f', erased {values["erased"]["strict"]}/48' if "erased" in values else ""
        print(f'{label}: {a["strict"]}/48 strict, {a["first"]}/24 first, '
              f'{a["both_consent"]}/24 consent pairs, {a["complete_services"]}/12 services{erased}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="command", required=True)
    for command in ("manifest", "check", "replay", "exchange", "score", "collect"):
        p = actions.add_parser(command)
        if command in ("manifest", "check"):
            continue
        p.add_argument("--out", type=Path, required=True)
        if command == "replay":
            p.add_argument("--workers", type=int, default=4, choices=range(1, 9))
        if command == "score":
            p.add_argument("--answers", type=Path, required=True)
        if command == "collect":
            p.add_argument("--label", choices=("large", "granite"), required=True)
            p.add_argument("--weights", type=Path, required=True)
            p.add_argument("--port", type=int, required=True)
            p.add_argument("--guided", action="store_true")
    args = parser.parse_args()
    if args.command == "manifest":
        print(canonical(protocol.manifest()))
        return
    if args.command == "check":
        show(score.check())
        return
    if args.out.exists() or args.out.is_symlink():
        parser.error("choose an unused output path")
    if args.command == "collect":
        study.collect(args.label, args.port, args.weights, args.out, guided=args.guided)
    elif args.command == "replay":
        result = score.check()
        ledger = catalog.audit(workers=args.workers)
        catalog.verify(ledger)
        save(args.out, ledger)
        if canonical(ledger) != canonical(read(study.ROOT / "ledger.json")):
            raise ValueError("different service outputs")
        show(result)
    else:
        from . import client
        _, ledger = study.load()
        if args.command == "exchange":
            save(args.out, client.interact(sys.stdin.buffer, sys.stdout.buffer, ledger))
        else:
            result = client.verify(read(args.answers), ledger)
            own, erased = score.grade(result), score.grade(result, "erased")
            data = dict(models=dict(external=dict(own=own, erased=erased, usage=None,
                                                  masked=score.twins(result, erased=True))))
            totals = score.overview(data)
            save(args.out, dict(**data, summary=totals))
            show(totals)


if __name__ == "__main__":
    main()
