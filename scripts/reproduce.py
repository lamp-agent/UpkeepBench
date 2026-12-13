"""Re-score archived actions with Docker and compare exact outcomes to the study."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from upkeepbench.lab.catalog import build, hash_value
from upkeepbench.lab.experiment import experiment, save
from upkeepbench.lab.panel import read_submissions
from upkeepbench.lab.reports import load_checked

ARCHIVE = ROOT / "studies" / "lab-v0.2"
TRIALS = {
    "pilot42": ("pilot", "no_preview", False),
    "pilot-ephemeral42": ("pilot", "ephemeral", False),
    "pilot-single_layer42": ("pilot", "single_layer", False),
    "pilot-extended42": ("pilot", "no_preview", True),
    "qwen-full-42": ("qwen-full", "no_preview", False),
    "qwen-full-extended42": ("qwen-full", "no_preview", True),
    "qwen-ablated-42": ("qwen-ablated", "no_records", False),
    "qwen-ablated-extended42": ("qwen-ablated", "no_records", True),
}


def inputs(archive, source):
    path = archive / (source + ".jsonl")
    return hashlib.sha256(path.read_bytes()).hexdigest(), read_submissions([path], build(42))


def evidence(report, source):
    digest, actions = inputs(ARCHIVE, source)
    flags = {}
    for r in report["rows"]:
        if [h["action"] for h in r["history"]] != actions[r["id"]]:
            raise ValueError("recorded actions do not match this submission")
        flags[r["id"]] = {
            "ok": r["ok"], "passed": r["passed"], "edits": r["files_changed"],
            "checks": [c["pass"] for c in r["checks"]],
        }
    main = {k: report[k] for k in ("protocol", "panel_sha256", "checks_sha256", "backend",
                                    "image", "policy", "seed", "split", "mode", "stress")}
    main.update(source=source, submission_sha256=digest, outcomes_sha256=hash_value(flags))
    return {**main, "macro": report["summary"]["macro"],
            "ci95": report["summary"]["ci95"]["durable"]}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--trial", choices=[*TRIALS, "all"], default="qwen-full-extended42")
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--workers", type=int, default=2)
    cli.add_argument("--from-reports", type=Path,
                     help="check existing runs with their original filenames, without Docker")
    args = cli.parse_args()
    index = json.loads((ARCHIVE / "results.json").read_bytes())["lab"]
    args.out.mkdir(parents=True, exist_ok=False)
    for name in TRIALS if args.trial == "all" else [args.trial]:
        source, mode, stress = TRIALS[name]
        expected = index[name]
        digest, submissions = inputs(ARCHIVE, source)
        if digest != expected["submission_sha256"]:
            raise ValueError("archived action file changed")
        if args.from_reports:
            report = load_checked(args.from_reports / (name + ".json"))
        else:
            report = experiment(seed=42, split="all", workers=args.workers, mode=mode,
                                label=expected["policy"], submissions=submissions, stress=stress)
            save(args.out / (name + ".json"), report)
        result = evidence(report, source)
        save(args.out / (name + "-evidence.json"), result)
        if any(result[k] != v for k, v in expected.items() if k not in ("macro", "ci95")):
            raise ValueError(f"mismatch for {name}, inspect the new evidence")
        print(f"{name} matches all episode flags, changed files and probe outcomes.")


if __name__ == "__main__":
    main()
