"""Book the highest priority per minute that still fits, without reading letters.

Run from the repository root with fresh output paths.
    python examples/attention_client.py --fresh-layout --out runs/answers.json
    python -m upkeepbench.attention score --answers runs/answers.json --out runs/scores.json
"""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import sys


def decide(request):
    """Use only the legal actions and the visible costs and priority weights."""
    view = json.loads(request["messages"][-1]["content"])
    menu = request["response_format"]["json_schema"]["schema"]["properties"]["action"]["enum"]
    bookings = sorted(option for option in menu if option.startswith("book "))

    def priority(option):
        queue = view["queues"][option.split()[1]]
        return Fraction(queue["weight"], queue["minutes"])

    return dict(action=max(bookings, key=priority, default="close"))


def run(path, *, fresh=False, letters=False):
    cmd = [sys.executable, "-m", "upkeepbench.attention", "exchange", "--out", str(path)]
    if fresh:
        cmd.append("--fresh-layout")
    if letters:
        cmd.append("--letters")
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
    flags = parser.add_mutually_exclusive_group()
    flags.add_argument("--fresh-layout", action="store_true", help="reshuffle boards, queue labels and branches")
    flags.add_argument("--letters", action="store_true", help="only test the first decisions of matched worklists")
    args = parser.parse_args()
    run(args.out, fresh=args.fresh_layout, letters=args.letters)
