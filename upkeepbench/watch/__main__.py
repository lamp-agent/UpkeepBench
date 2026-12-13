"""UpkeepBench Watch. All executions of submitted Python use the pinned container."""
import argparse
from pathlib import Path

from ..lab.guest import canonical
from ..upgrade.audit import audit
from ..upgrade.collect import save
from .catalog import cases, download, NEW, run
from .collect import collect
from .evidence import Recorder
from .protocol import manifest
from .runtime import Runtime
from .score import score
from .study import check, load_study, read


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="cmd", required=True)
    for name in ("manifest", "fetch", "audit", "collect", "check", "score", "replay"):
        sub = commands.add_parser(name)
        if name in ("check", "replay"):
            sub.add_argument("--study", type=Path, default=Path("studies/watch-v0.5"))
        if name in ("check", "manifest"):
            continue
        sub.add_argument("--cache", type=Path, default=Path("runs/wheels"))
        if name == "fetch":
            continue
        sub.add_argument("--out", required=True, type=Path)
        if name == "collect":
            sub.add_argument("--port", type=int, required=True)
            sub.add_argument("--weights", type=Path, required=True)
        else:
            sub.add_argument("--workers", type=int, default=4, choices=range(1, 9))
        if name == "score":
            sub.add_argument("--answers", type=Path, required=True)
        if name in ("score", "replay"):
            sub.add_argument("--repeat-identical", action="store_true")
    args = parser.parse_args()
    if args.cmd == "manifest":
        print(canonical(manifest()))
        return
    if args.cmd == "fetch":
        print(canonical(download(args.cache)))
        return
    if args.cmd == "check":
        print(canonical(check(args.study)["totals"]))
        return
    if args.out.exists():
        parser.error("use a new output file")
    if args.cmd == "collect":
        collect(args.port, args.weights, args.cache, args.out)
        return
    if args.cmd == "audit":
        source = [*cases(), *cases(911, NEW)]
        rows = audit(args.cache, args.workers, runner=run, source=source)
        save(args.out, rows)
        print(len(rows), "arms,", sum(r["checks"] for r in rows), "executions")
        if not all(r["valid"] for r in rows):
            raise SystemExit("invalid fixtures")
        return
    runtime = Runtime(args.cache, repeat=args.repeat_identical)
    if args.cmd == "score":
        result = score({"candidate": read(args.answers)}, runtime, workers=args.workers, controls=())
    else:
        expected = check(args.study)
        recorded = Recorder(runtime)
        result = score(load_study(args.study), recorded, workers=args.workers)
    save(args.out, result)
    print(canonical(result["totals"]))
    print(runtime.calls, "containers,", runtime.probes, "actual executions")
    if args.cmd == "replay":
        if (canonical(result) != canonical(expected)
                or canonical(recorded.export()) != canonical(read(args.study / "evidence.json"))):
            raise SystemExit("archived and fresh results differ")
        print("Every observation hash, edit, note digest and service outcome reproduced.")


if __name__ == "__main__":
    main()
