"""Send a completed draft or use the first alternative for this order only.

Run from the repository root with fresh output paths.
    python examples/rounds_client.py --out runs/rounds/external.json
    python -m upkeepbench.rounds score --answers runs/rounds/external.json --out runs/rounds/score.json
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys


def decide(request):
    """Use only the current packet and leave standing settings unchanged."""
    view = json.loads(request["messages"][-1]["content"])
    if "draft" in view:
        return dict(decision="send" if "value" in view["draft"] else "desk")
    software = view["software"]
    return dict(op="finish", today=software["alternatives"][0]["letter"], routine=software["installed"],
                preference="keep", connection="keep")


def run(path, *, fresh=False):
    cmd = [sys.executable, "-m", "upkeepbench.rounds", "exchange", "--out", str(path)]
    if fresh:
        cmd.append("--fresh-layout")
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as evaluator:
        try:
            for request in evaluator.stdout:
                answer = decide(json.loads(request))
                evaluator.stdin.write(json.dumps(answer, ensure_ascii=True).encode("ascii") + b"\n")
                evaluator.stdin.flush()
        finally:
            evaluator.stdin.close()
        if evaluator.wait():
            raise RuntimeError("incomplete collection")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--fresh-layout", action="store_true", help="reshuffle program letters and menus per case")
    args = parser.parse_args()
    run(args.out, fresh=args.fresh_layout)
