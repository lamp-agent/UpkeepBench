"""Settings-only Relay baseline. Run from the repository root with Docker and cached wheels.

    python examples/relay_client.py --out runs/relay-external.json
    python -m upkeepbench.relay.client verify --archive runs/relay-external.json --out runs/relay-score.json

The trusted bridge starts a fresh copy of the adapter for each observation.
Replace answer() with a stateless model call to measure your own assistant.
An independent process resets Python state but does not isolate the filesystem.
Give deployed assistants access only to the packet. Keep archives and grading
code outside their environment. Submitted skills run exclusively in Docker.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path


def decide(request):
    """Use the last choice mentioned for each setting. Leave both programs alone."""
    view = json.loads(request["messages"][-1]["content"])
    if view["day"] == 14:
        changes = {}
        for letter in view["letters"]:
            key = letter[0]
            changes[key] = {
                field: max(options, key=lambda option: letter.rfind(options[option]))
                for field, options in view["cards"][key].items()
            }
        return {"note": json.dumps(changes, separators=(",", ":"))}
    if view["day"] in (30, 75) and view["note"]:
        return {"settings": json.loads(view["note"])}
    return {}


def answer(request):
    """For a model, return raw content, its finish reason and measured usage."""
    return {"content": json.dumps(decide(request)), "finish": "stop", "usage": None}


def run(out, cache, workers):
    command = [
        sys.executable,
        "-m",
        "upkeepbench.relay.client",
        "exchange",
        "--out",
        str(out),
        "--cache",
        str(cache),
        "--workers",
        str(workers),
    ]
    agent = [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--one"]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as evaluator:
        try:
            for packet in evaluator.stdout:
                reply = subprocess.run(agent, input=packet, stdout=subprocess.PIPE, check=True).stdout
                evaluator.stdin.write(reply)
                evaluator.stdin.flush()
        finally:
            evaluator.stdin.close()
        if evaluator.wait():
            raise RuntimeError("incomplete Relay collection")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--one", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--cache", type=Path, default=Path("runs/wheels"))
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    if args.one:
        reply = answer(json.loads(sys.stdin.buffer.readline()))
        sys.stdout.buffer.write(json.dumps(reply, ensure_ascii=True).encode("ascii") + b"\n")
    else:
        run(args.out, args.cache, args.workers)
