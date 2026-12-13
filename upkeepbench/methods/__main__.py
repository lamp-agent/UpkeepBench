"""UpkeepBench Methods. Check saved evidence, re-execute jobs or query local editors."""
from __future__ import annotations

import argparse
from pathlib import Path

from ..lab.guest import canonical
from ..upgrade.collect import save
from ..watch.evidence import Recorder
from ..watch.runtime import Runtime
from ..watch.study import read
from . import availability, capture, study, system


def parser():
    root = argparse.ArgumentParser(description=__doc__)
    root.add_argument("--study", type=Path, default=Path("studies/methods-v0.6"))
    root.add_argument("--original", type=Path, default=Path("studies/watch-v0.5"))
    commands = root.add_subparsers(dest="cmd", required=True)
    commands.add_parser("check", help="offline validation, no model or job execution")
    for name in ("replay", "format", "availability", "system"):
        sub = commands.add_parser(name)
        sub.add_argument("--out", required=True, type=Path)
        if name in ("system", "replay"):
            sub.add_argument("--cache", type=Path, default=Path("runs/wheels"))
        if name == "replay":
            sub.add_argument("--workers", type=int, default=4, choices=range(1, 9))
        else:
            sub.add_argument("--label", required=True,
                             choices=study.MODELS if name == "system" else study.SMALL)
            sub.add_argument("--weights", required=True, type=Path)
            sub.add_argument("--port", required=True, type=int)
    return root


def print_results(result):
    for label, row in result["systems"]["totals"].items():
        print(label, f'{row["repaired"]}/{row["workflows"]} repairs,',
              f'{row["strict"]}/{row["paths"]} strict,',
              f'{row["recovered"]}/{row["recovery_eligible"]} eligible recoveries')
    for name, arms in (("format", ("json", "schema")), ("availability", ("schema", "dynamic"))):
        for label, data in result[name].items():
            report = data["overall"]
            print(name, label, "accepted", *(f'{a}={report[a]["accepted"]}/{report["n"]}' for a in arms))
    print("Transfer", canonical(result["transfer"]["totals"]))


def main():
    cli = parser()
    args = cli.parse_args()
    dest, source = args.study, args.original
    if args.cmd == "check":
        print_results(study.check(dest, source))
        return
    if args.out.exists():
        cli.error("use a new output file")
    if args.cmd == "replay":
        expected = study.check(dest, source)
        runtime = Runtime(args.cache)
        ledger = Recorder(runtime)
        actual = study.evaluate(dest, source, ledger, workers=args.workers)
        save(args.out, actual)
        print(runtime.calls, "containers,", runtime.probes, "executions")
        if (canonical(actual) != canonical(expected)
                or canonical(ledger.export()) != canonical(read(dest / "evidence.json"))):
            raise SystemExit("fresh jobs differ from archived evidence")
        print_results(actual)
        return

    spec = read(dest / (args.cmd + "-design.json"))
    server = capture.Server(args.weights, args.port, args.out, spec)
    if args.cmd == "system":
        system.collect_system(source, args.label, server, args.cache)
    elif args.cmd == "availability":
        availability.collect(source, args.label, server, study=dest)
    else:
        capture.collect_format(source, args.label, server)


if __name__ == "__main__":
    main()
