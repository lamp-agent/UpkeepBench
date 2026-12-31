"""Connect a trusted agent, replay a study and inspect the resulting effects."""

from __future__ import annotations

import argparse
import sqlite3
import subprocess
import sys
from pathlib import Path

from .. import __version__
from .core import Benchmark, available, read, write
from .page import summary
from .transport import DEFAULT_TIMEOUT


def parser():
    cli = argparse.ArgumentParser(prog="upkeepbench", description=__doc__)
    commands = cli.add_subparsers(dest="operation", required=True)
    commands.add_parser("doctor", help="check installed studies and replay a local example")
    init = commands.add_parser("init", help="copy a working Python client for autonomy")
    init.add_argument("destination", type=Path, nargs="?", default=Path("agent.py"))
    run = commands.add_parser("run", help="record a study in its native format", allow_abbrev=False)
    run.add_argument("study", choices=available(), nargs="?", default="autonomy")
    run.add_argument("--out", type=Path, required=True, help="new JSON file")
    run.add_argument(
        "--timeout", type=float, help=f"seconds per reply or exit (default {DEFAULT_TIMEOUT})"
    )
    agent = run.add_mutually_exclusive_group()
    agent.add_argument("--policy", help="built-in control name (see doctor for choices)")
    agent.add_argument("--client", type=Path, help="trusted Python file speaking JSON lines")
    agent.add_argument(
        "--command",
        nargs=argparse.REMAINDER,
        metavar="ARGV",
        help="trusted executable and separate arguments, consumes everything to its right",
    )
    run.add_argument(
        "--case", action="append", dest="cases", help="case ID, repeatable except on followup"
    )
    mode = run.add_mutually_exclusive_group()
    mode.add_argument("--cold", dest="cold", action="store_true", help="use the study's cold replay")
    mode.add_argument("--in-process", dest="cold", action="store_false", help="use in-process replay")
    run.set_defaults(cold=None)
    selections = run.add_argument_group("autonomy")
    selections.add_argument("--panel", help="calibration, extension, all or a service name")
    selections.add_argument("--cue", action="append", dest="cues", help="ordinary, signal or explicit")
    selections.add_argument("--history", action="append", dest="histories")
    selections.add_argument("--rotate", action="store_const", const=[0, 1, 2], dest="rotations")
    selections.add_argument("--reverse", action="store_const", const="reverse", dest="menu")
    cohort = run.add_argument_group("followup")
    for field in ("origin", "service", "repeat", "cell", "receipts", "sync"):
        cohort.add_argument("--" + field)
    check = commands.add_parser("inspect", help="replay evidence without calling the agent")
    check.add_argument("file", type=Path)
    page = commands.add_parser("report", help="render verified evidence as a standalone HTML file")
    page.add_argument("file", type=Path)
    page.add_argument("--out", type=Path, required=True)
    page.add_argument("--lang", choices=("en", "zh"), default="en")
    return cli


def _doctor():
    print(f"UpkeepBench {__version__}  Python {sys.version.split()[0]}")
    for name in available():
        print(name, " ".join(Benchmark(name).policies))
    bench = Benchmark()
    report = bench.run(panel="mail-digest", cues=["ordinary"], histories=["exception"])
    verified = bench.inspect(report)
    if len(verified["episodes"]) != 1 or not verified["episodes"][0]["passed"]:
        raise ValueError("the autonomy control missed its example")
    print("Offline replay OK", summary(bench.name, verified))


def _run(args):
    bench = Benchmark(args.study)
    options = {k: v for k, v in vars(args).items() if v is not None and k not in {"study", "operation"}}
    if bench.name == "followup" and "cases" in options:
        if len(options["cases"]) != 1:
            raise ValueError("followup accepts one case")
        options["case"] = options.pop("cases")[0]
    report = bench.run(**options)
    print(summary(bench.name, report))
    print(args.out)


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.operation == "doctor":
            _doctor()
        elif args.operation == "init":
            source = Path(__file__).with_name("starter.py").read_text(encoding="utf8")
            print(write(args.destination, source))
        elif args.operation == "run":
            _run(args)
        else:
            doc = read(args.file)
            bench = Benchmark.from_report(doc)
            if args.operation == "inspect":
                print("Replay OK", summary(bench.name, bench.inspect(doc)))
            else:
                bench.report(doc, output=args.out, lang=args.lang)
                print(args.out)
        return 0
    except (
        RuntimeError,
        AttributeError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        OverflowError,
        OSError,
        sqlite3.Error,
        subprocess.SubprocessError,
    ) as exc:
        print("upkeepbench:", exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
