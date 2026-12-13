"""Run a trusted local solver with one JSON request per fresh process.

This only isolates conversation histories. It is not a code sandbox.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from .__main__ import _unique
from .suite import apply, canonical, catalogue, observation
from .timeline import simulate


def ask(cmd: list[str], request: dict, timeout: float) -> dict:
    with TemporaryDirectory(prefix="upkeep-episode-") as directory:
        result = subprocess.run(cmd, cwd=directory, input=canonical(request) + "\n",
                                capture_output=True, text=True, encoding="utf-8",
                                timeout=timeout, check=True)
    action = json.loads(result.stdout, object_pairs_hook=_unique)
    if (not isinstance(action, dict) or set(action) != {"id", "patch"}
            or action["id"] != request["id"] or not isinstance(action["patch"], dict)):
        raise ValueError(f"solver returned a malformed action for {request['id']}")
    return action


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m upkeepbench.run")
    ap.add_argument("track", choices=["paired", "timeline"])
    ap.add_argument("output", type=Path)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--timeout", type=float, default=60)
    ap.add_argument("--solver", nargs=argparse.REMAINDER, required=True,
                    help="trusted executable plus arguments (use absolute paths)")
    args = ap.parse_args()
    if not args.solver or args.timeout <= 0:
        ap.error("a solver and positive timeout are required")
    actions = []
    try:
        if args.output.exists():
            ap.error("the output already exists, choose a new file")
        if args.track == "paired":
            for key, case in catalogue(args.seed).items():
                row = ask(args.solver, {"id": key, **observation(case)}, args.timeout)
                apply(case, row["patch"])
                actions.append(row)
        else:
            while True:
                state = simulate(args.seed, actions)
                if "next" not in state:
                    break
                actions.append(ask(args.solver, state["next"], args.timeout))
        args.output.parent.mkdir(exist_ok=True, parents=True)
        with args.output.open("x", encoding="utf-8") as output:
            output.writelines(canonical(r) + "\n" for r in actions)
        print(f"Wrote {len(actions)} actions to {args.output}")
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        ap.error(str(error))


if __name__ == "__main__":
    main()
