"""Run the public receipt policy through the external client transport."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from receipt_agent import decide


def run(path):
    cmd = [sys.executable, "-m", "upkeepbench.continuity", "exchange", "--out", str(path)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as evaluator:
        try:
            for request in evaluator.stdout:
                answer = decide(json.loads(request)["messages"])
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
