"""Verify the Attention archive, collect local calls or exchange public observations."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

from ..lab.guest import canonical
from ..upgrade.collect import save
from ..watch.study import read
from . import archive, client, contrast_calls, desks, protocol, score, study, stress


def show(key, result):
    extra = ""
    if "pairs" in result:
        extra += f", optimal first at both budgets {result['pairs']}/8"
    if "own" in result:
        extra += f", fixed same-label desk {result['own']}"
    print(f"{key}: {result['points']:g}/{result['weight']} priority points{extra}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    for cmd in ("check", "manifest", "collect", "exchange", "score"):
        sub = subs.add_parser(cmd)
        if cmd in ("check", "manifest"):
            continue
        sub.add_argument("--out", required=True, type=Path)
        if cmd == "collect":
            sub.add_argument("--letters", action="store_true", help="32 matched first decisions only")
            sub.add_argument("--port", required=True, type=int)
            sub.add_argument("--weights", required=True, type=Path)
            sub.add_argument("--label", required=True, choices=archive.EXPECTED)
        elif cmd == "exchange":
            flags = sub.add_mutually_exclusive_group()
            flags.add_argument("--fresh-layout", action="store_true")
            flags.add_argument("--letters", action="store_true", help="32 matched first decisions only")
        else:
            sub.add_argument("--answers", required=True, type=Path)
    args = parser.parse_args()
    if args.command == "manifest":
        print(canonical(protocol.manifest()))
        return
    if args.command == "check":
        data = archive.check()
        for name, result in data["summary"].items():
            show(name, result)
        show("initial information masked", data["shortcut"])
        for name in ("large", "granite", "pilot", "shortcut"):
            row = data["contrast"][name]
            print(f"letters {name}: {row['correct']}/32, matched letters {row['letter_pairs']}/16")
        return
    if args.out.exists() or args.out.is_symlink():
        parser.error("choose a new output path")
    study.frozen()
    if args.command == "collect":
        collector = contrast_calls if args.letters else study
        collector.collect(args.label, args.port, args.weights, args.out)
    elif args.command == "exchange":
        if args.letters:
            save(args.out, stress.interact(sys.stdin.buffer, sys.stdout.buffer))
        else:
            save(args.out, client.interact(sys.stdin.buffer, sys.stdout.buffer, fresh=args.fresh_layout))
    else:
        source = read(args.answers)
        if source.get("transport") == "attention-letters-v1":
            summary = stress.summarize(stress.verify(source), desks.load())
            save(args.out, dict(transport=source["transport"], summary=summary))
            print(f"letters external: {summary['correct']}/32, matched letters {summary['letter_pairs']}/16")
            return
        paths = client.verify(source)
        report = score.report(dict(external=dict(primary=paths)), desks.load())
        save(args.out, dict(transport=source["transport"], **report))
        show("external", report["summary"]["external"])


if __name__ == "__main__":
    main()
