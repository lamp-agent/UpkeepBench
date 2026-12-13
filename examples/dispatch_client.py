"""Read up to three messages, remember installed choices and leave settings alone.

Run from the repository root with a fresh output path.
    python examples/dispatch_client.py --out runs/dispatch/external.json
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys


def decide(request):
    """This example uses only the current public observation."""
    view = json.loads(request["messages"][-1]["content"])
    if not view["history"]:
        recent = sorted(view["mail"], key=lambda item: item["date"], reverse=True)
        ids = [item["id"] for item in recent[:min(3, view["opens_left"])]]
        return dict(op="open", ids=ids, note="")
    note = ""
    if view["review"] == "first":
        note = "".join(setting["installed"] for setting in view["settings"])
    return dict(op="commit", ids=[], note=note)


def run(path):
    cmd = [sys.executable, "-m", "upkeepbench.dispatch", "exchange", "--out", str(path)]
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
    run(parser.parse_args().out)
