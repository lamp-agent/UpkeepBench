"""Run from the project root. Replace decide() with a trusted local agent adapter."""
import argparse
import json
from pathlib import Path
import subprocess
import sys


def decide(request):
    # A no-op calibration policy. No model is called and no token costs are incurred.
    # A real client returns the unedited model text, finish reason and request telemetry.
    if [m["role"] for m in request["messages"]] != ["system", "user"]:
        raise ValueError("unexpected conversation")
    return dict(content='{"actions":[],"note":""}', finish="stop",
                usage=dict(prompt_tokens=0, completion_tokens=0, elapsed_ms=0))


def run(path, cache, label, decide_one):
    cmd = [sys.executable, "-m", "upkeepbench.bridge", "--out", str(path),
           "--cache", str(cache), "--label", label]
    count = 0
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as evaluator:
        try:
            for line in evaluator.stdout:
                response = decide_one(json.loads(line))
                encoded = json.dumps(response, ensure_ascii=True, allow_nan=False)
                evaluator.stdin.write(encoded.encode("ascii") + b"\n")
                evaluator.stdin.flush()
                count += 1
        finally:
            evaluator.stdin.close()
        if evaluator.wait():
            raise RuntimeError("bridge did not finish")
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--cache", default=Path("runs/wheels"), type=Path)
    args = parser.parse_args()
    print(run(args.out, args.cache, "hold-example", decide), "replies")
