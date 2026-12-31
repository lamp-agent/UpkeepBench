"""Command line entry point for UpkeepBench dev."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .grading import grade
from .suite import canonical, catalogue, control, observation


def _unique(pairs: list[tuple]) -> dict:
    obj = {}
    for key, val in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON key: {key!r}")
        obj[key] = val
    return obj


def read_submission(path: Path) -> dict:
    patches = {}
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line, object_pairs_hook=_unique)
        if (not isinstance(row, dict) or set(row) != {"id", "patch"}
                or not isinstance(row["id"], str) or not isinstance(row["patch"], dict)):
            raise ValueError(f"expected an id and patch on line {number}")
        if row["id"] in patches:
            raise ValueError(f"duplicate episode on line {number}")
        patches[row["id"]] = row["patch"]
    return patches


def show(label: str, report: dict) -> None:
    row = report["macro"]
    metrics = ("joint", "all_six", "replay_on_faults", "durable_on_faults",
               "control_drift", "regression")
    print(f"{label:<12}" + "".join(f"{row[k]:>10.1%}" for k in metrics)
          + f"{row['edits_per_case']:>9.2f}")


def main(argv=None) -> int | None:
    argv = list(sys.argv[1:] if argv is None else argv)
    sdk = {
        "doctor": "check local engines and run a small offline trial",
        "init": "write a starter Python agent",
        "run": "run a trusted agent or a built-in policy",
        "inspect": "recompute outcomes from recorded decisions",
        "report": "render a verified run as offline HTML",
    }
    if argv and argv[0] in sdk:
        from .sdk import main as sdk_main

        return sdk_main(argv)
    if argv and argv[0] == "compare":
        from .compare.__main__ import main as compare_main

        return compare_main(argv[1:])
    ap = argparse.ArgumentParser(
        prog="upkeepbench",
        description="Evaluate whether an assistant keeps shared work in order across restarts.",
    )
    ap.add_argument("--version", action="version", version=__version__)
    subs = ap.add_subparsers(dest="command", required=True)
    for name, help_text in {**sdk, "compare": "detect regressions between two verified runs"}.items():
        subs.add_parser(name, help=help_text)
    legacy = {
        "demo": "run the original patch controls",
        "export": "write patch observations and a blank submission",
        "score": "grade a patch submission",
    }
    for name, help_text in legacy.items():
        p = subs.add_parser(name, help=help_text)
        p.add_argument("--seed", type=int, default=42)
        if name == "score":
            p.add_argument("submission", type=Path)
        if name == "export":
            p.add_argument("destination", type=Path)
        else:
            p.add_argument("--report", type=Path, help="write a JSON report including probe outcomes")
    args = ap.parse_args(argv)
    try:
        cases = catalogue(args.seed)
        if args.command == "export":
            args.destination.mkdir(parents=True, exist_ok=True)
            obs = args.destination / "observations.jsonl"
            blank = args.destination / "submission.jsonl"
            if obs.exists() or blank.exists():
                raise ValueError("choose a new export directory to avoid overwriting work")
            obs.write_text("".join(canonical({"id": key, **observation(c)}) + "\n"
                                   for key, c in cases.items()), encoding="utf-8")
            blank.write_text("".join(canonical({"id": key, "patch": {}}) + "\n"
                                     for key in cases), encoding="utf-8")
            print(f"{len(cases)} observations and a no-change template in {args.destination}")
            return
        print(f"UpkeepBench {__version__}   public dev   seed={args.seed}   n={len(cases)}")
        print("policy           Joint      All6    Replay   Durable     Drift   Regress    Edits")
        if args.command == "score":
            if args.report and args.report.resolve() == args.submission.resolve():
                raise ValueError("report and submission must be different files")
            result = grade(args.seed, read_submission(args.submission))
            show("candidate", result)
        else:
            result = {}
            for name in ("noop", "replay", "reference"):
                patches = {key: control(case, name) for key, case in cases.items()}
                result[name] = grade(args.seed, patches)
                show(name, result[name])
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n",
                                   encoding="utf-8")
    except (ValueError, OSError) as error:
        ap.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
