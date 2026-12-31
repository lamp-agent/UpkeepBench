"""Compare two local agent runs offline, replaying the recorded decisions without a model."""

from __future__ import annotations

import argparse
import sqlite3
import subprocess
import sys
from pathlib import Path

from ..incidents.study import save
from . import compare_files


def show(report):
    count = report["summary"]
    print(
        f"{report['study']}  {report['status']}  checkpoints {count['cases']}  unattended {count['passive']}"
    )
    if report["study"] == "followup":
        paths = count["paths"]
        print(
            f"Applied paths {paths['tasks']}  passed all dates {paths['base_passed']} -> "
            f"{paths['candidate_passed']}  withheld paths are diagnostic only"
        )
    elif "paths" in count:
        paths = count["paths"]
        print(
            f"Whole histories {paths['tasks']}  passed {paths['base_passed']} -> "
            f"{paths['candidate_passed']}  lost {paths['lost']}  gained {paths['gained']}  "
            f"neither {paths['neither']}"
        )
    for cue, group in report.get("by_cue", {}).items():
        paths = group["paths"]
        print(
            f"  {cue}  lost {paths['lost']}  gained {paths['gained']}  neither {paths['neither']}  "
            f"efficient {group['base_efficient']} -> {group['candidate_efficient']}"
        )
    print(
        f"Passed both {count['both']}  lost {count['lost']}  gained {count['gained']}  "
        f"neither {count['neither']}  regressions {count['regressions']}"
    )
    print(
        f"New damage {count['new_damage']}  avoided damage {count['avoided_damage']}  "
        f"changed starts {count['changed_starts']}  control decisions {report['diagnostics']['cases']}"
    )
    delta = count["costs"]["delta"]
    print("Cost changes", "  ".join(f"{k} {v:+}" for k, v in delta.items() if v is not None))
    for key, row in report["cases"].items():
        if row["regression"]:
            print("Example", key, "lost checks", row["lost_checks"], "lost fields", row["lost_fields"])
            first = row["first_divergence"]
            if first:
                print("First action difference", first["key"], "turn", first["turn"])
            print("First result difference", row["first_result_change"])
            break
    return int(report["status"] == "regression")


def main(argv=None):
    cli = argparse.ArgumentParser(prog="python -m upkeepbench.compare", description=__doc__)
    cli.add_argument("base", type=Path, help="original verified run JSON")
    cli.add_argument("candidate", type=Path, help="candidate run JSON for the same study and panel")
    cli.add_argument("--out", type=Path, help="write all matched decisions to a new JSON file")
    args = cli.parse_args(argv)
    try:
        if args.out is not None and args.out.exists():
            raise FileExistsError("choose a new output path")
        result = compare_files(args.base, args.candidate)
        if args.out is not None:
            save(args.out, result)
        return show(result)
    except (KeyError, TypeError, IndexError, AttributeError, RecursionError, OverflowError):
        print("compare: malformed run", file=sys.stderr)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError, sqlite3.Error) as error:
        print("compare:", error, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
