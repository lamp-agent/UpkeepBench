"""Reproduce the Rounds maintenance experiment or connect an external agent."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

from ..lab.guest import canonical
from ..upgrade.collect import save
from ..watch.catalog import download
from ..watch.study import read
from . import archive, catalog, client, protocol, score, study


def show(name, summary):
    a = summary["ordinary"]
    p = a["primary"]
    print(f'{name}: opened {p["openings"]}/16, shipped {p["now"]}/64, strict {p["strict"]}/64, '
          f'rotated {a["rotated"]["strict"]}/64, reminder {summary["reminder"]["primary"]["strict"]}/64')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_subparsers(dest="command", required=True)
    for name in ("manifest", "check", "fetch", "replay", "exchange", "score", "collect"):
        p = options.add_parser(name)
        if name in ("manifest", "check"):
            continue
        if name in ("fetch", "replay"):
            p.add_argument("--cache", type=Path, required=True)
            if name == "fetch":
                continue
            p.add_argument("--workers", type=int, default=4, choices=range(1, 9))
        p.add_argument("--out", type=Path, required=True)
        if name == "exchange":
            p.add_argument("--fresh-layout", action="store_true")
        if name == "score":
            p.add_argument("--answers", type=Path, required=True)
        if name == "collect":
            p.add_argument("--port", type=int, required=True)
            p.add_argument("--weights", type=Path, required=True)
            p.add_argument("--label", required=True, choices=["large", "granite"])
    args = parser.parse_args()
    if args.command == "manifest":
        print(canonical(protocol.manifest()))
        return
    if args.command == "fetch":
        print(canonical(download(args.cache)))
        return
    if args.command == "check":
        data = archive.check()
        for key, d in data["models"].items():
            show(key, d["summary"])
        show("pilot sensitivity", data["sensitivity"])
        print("Blind upper bound", data["enumeration"]["blind_ceiling"], "/ 64")
        print("Cold service audit", canonical(data["ledger"]))
        return
    if args.out.exists() or args.out.is_symlink():
        parser.error("choose a new output path")
    if args.command == "collect":
        study.collect(args.label, args.port, args.weights, args.out)
    elif args.command == "replay":
        archive.check()
        rows = catalog.audit(args.cache, workers=args.workers)
        catalog.verify(rows)
        save(args.out, rows)
        if canonical(rows) != canonical(read(study.ROOT / "executions.json")):
            raise ValueError("different runtime outputs")
        print(f"{len(rows)} identical installations")
    else:
        _, table = study.load()
        if args.command == "exchange":
            data = client.interact(sys.stdin.buffer, sys.stdout.buffer, table, fresh=args.fresh_layout)
            save(args.out, data)
        else:
            source = read(args.answers)
            rows = score.Judge(table).evaluate(client.verify(source, table))
            summary = score.summarize(rows)
            save(args.out, dict(transport=source["transport"], rows=rows, summary=summary))
            show("external", summary)


if __name__ == "__main__":
    main()
