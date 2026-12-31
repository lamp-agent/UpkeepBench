"""Compare two trusted adapters on the same public mail requests. Requires an installed UpkeepBench."""

from __future__ import annotations

import argparse
from pathlib import Path

from upkeepbench import Benchmark
from upkeepbench.compare import compare_runs


def keep_saved(packet):
    """Serve mail using the current file, regardless of outstanding user changes."""
    return {"action": "serve", "today": "saved", "save": "keep"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="new directory for receipts and the offline page")
    folder = parser.parse_args().destination
    folder.mkdir(parents=True)
    bench = Benchmark("autonomy")
    panel = {"panel": "mail-digest", "cues": ["ordinary"]}
    before = bench.run(agent=keep_saved, out=folder / "saved.json", **panel)
    after = bench.run(policy="selective", out=folder / "selective.json", **panel)
    change = compare_runs(before, after)
    paths = change["summary"]["paths"]
    print(
        f"Complete histories passed {paths['base_passed']} -> {paths['candidate_passed']} of {paths['tasks']}"
    )
    bench.report(before, output=folder / "saved.html")
    print(folder / "saved.html")


if __name__ == "__main__":
    main()
