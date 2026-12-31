"""Create a proposed inventory from a public checkout for review by maintainers."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from upkeepbench.incidents.study import save
from upkeepbench.release.inventory import LOCK, check, propose


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument(
        "--check",
        action="store_true",
        help="compare the current checkout with its committed inventory and tracked paths",
    )
    action.add_argument(
        "--out",
        type=Path,
        help="a new file outside the release inventory",
    )
    args = parser.parse_args()
    dest = args.out.resolve() if args.out else None
    if dest and dest.is_relative_to(ROOT) and not dest.is_relative_to(ROOT / "runs"):
        parser.error("write a proposal under runs/ or outside the repository")
    try:
        paths = (
            subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
            .decode()
            .split("\0")
        )
        listed = set(paths) - {"", LOCK.relative_to(ROOT).as_posix()}
        proposal = propose(ROOT)
        included = set(proposal["public"]) | {
            "upkeepbench/" + f for f in proposal["package"]
        }
        if included != listed:
            raise ValueError(
                f"resolve {len(included - listed)} untracked and {len(listed - included)} "
                "unregistered tracked files before generating a lock"
            )
        if args.check:
            if LOCK.relative_to(ROOT).as_posix() not in paths:
                raise ValueError("the release lock must be tracked")
            if check(source=ROOT)["release_id"] != proposal["release_id"]:
                raise ValueError("the checkout differs from the proposed inventory")
        else:
            save(dest, proposal)
        print("Evaluation protocol", proposal["protocol_id"])
        print("Public distribution", proposal["release_id"])
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
