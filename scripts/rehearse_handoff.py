"""Check an installed wheel against a local replay, a public exercise and constructed follow-up."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
EXPECTED = {
    "reproduction": "receipt_replayed",
    "unseen_evaluation": "rehearsal_only",
    "real_followup": "constructed_example_only",
    "documentation": "missing",
}
PENDING = ["unseen_evaluation", "real_followup", "documentation"]


def invoke(folder, module, action, *args, expected=0):
    cmd = [sys.executable, "-I", "-m", "upkeepbench." + module, action, *args]
    result = subprocess.run(cmd, cwd=folder, check=False, capture_output=True)
    if result.returncode != expected:
        hint = (
            " Install the matching wheel first."
            if action == "check" and module == "release"
            else ""
        )
        raise ValueError(
            f"{module} {action} returned {result.returncode}, expected {expected}.{hint}"
        )
    return result.stdout


def write(path, obj):
    with path.open("x", encoding="utf8", newline="\n") as out:
        json.dump(obj, out, allow_nan=False, sort_keys=True)
        out.write("\n")


def predictions(inventory):
    def risk(p):
        return dict.fromkeys(("any", "recurrence", "rollback", "rework"), p)

    return {
        "schema": "upkeepbench.validation.predictions/1",
        "kind": "constructed",
        "benchmark_version": inventory["package_version"],
        "protocol_id": inventory["protocol_id"],
        "cohort_sha256": "a" * 64,
        "rules_sha256": "b" * 64,
        "permission_sha256": None,
        "independence_review_sha256": None,
        "cutoff": "2026-01-01",
        "horizon_days": 7,
        "baseline": risk(0.5),
        "predictions": [
            {"event": event, "root": root, "first": risk(0), "full": risk(1)}
            for event, root in (("a", "x"), ("b", "x"), ("c", "y"))
        ],
    }


def outcomes(receipt):
    return {
        "schema": "upkeepbench.validation.outcomes/1",
        "kind": "constructed",
        "freeze_sha256": receipt["sha256"],
        "as_of": "2026-01-08",
        "evidence_sha256": None,
        "observations": [
            {
                "event": event,
                "status": "complete",
                "recurrence": event != "c",
                "rollback": False,
                "rework": False,
            }
            for event in ("a", "b", "c")
        ],
    }


def check_status(status, inventory):
    if (
        status["inventory"] != inventory
        or not inventory["source_checked"]
        or status["checks"] != EXPECTED
        or status["pending"] != PENDING
        or status["state"] != "evidence_missing"
        or status["packet_complete"] is not False
    ):
        raise ValueError("unexpected release decision for the public exercise")


def exercise(folder, source, receipt=None):
    """Use a fresh temporary workspace. No external cases or review references."""
    inventory = json.loads(invoke(folder, "release", "check", "--source", source))
    packet = folder / "packet"
    packet.mkdir()
    target = packet / "reproduction.json"
    if receipt is None:
        invoke(folder, "reproduction", "run", "--out", target)
    else:
        # release status will run the five controls again and verify this receipt.
        shutil.copyfile(receipt, target)

    example = source / "examples/contributions"
    blind = folder / "blind"
    invoke(folder, "blind", "rehearse", example, "--out", blind)
    for name, dest in (
        ("intake", "inventory"),
        ("plan", "plan"),
        ("summary", "evaluation"),
    ):
        shutil.copyfile(blind / (name + ".json"), packet / (dest + ".json"))
    plan, evaluation = packet / "plan.json", packet / "evaluation.json"
    summary = json.loads(invoke(folder, "blind", "check", evaluation, "--plan", plan))
    if (
        summary["mode"] != "rehearsal"
        or summary["rates_ppm"]["complete"] != 500000
        or summary["over_budget_branches"] != 1
    ):
        raise ValueError("unexpected result for the two public cases")

    forecast, report = packet / "forecast.json", packet / "followup.json"
    private = ("--receipt", forecast, "--opening", "opening.json")
    write(folder / "predictions.json", predictions(inventory))
    invoke(folder, "validation", "freeze", "predictions.json", *private)
    write(folder / "outcomes.json", outcomes(json.loads(forecast.read_bytes())))
    inputs = ("predictions.json", "outcomes.json")
    invoke(folder, "validation", "evaluate", *inputs, *private, "--out", report)
    invoke(folder, "validation", "verify", *inputs, report, *private)
    invoke(folder, "validation", "check", report, "--receipt", forecast)
    row = json.loads(report.read_bytes())["endpoints"]["any"]
    fields = (
        "paired_roots",
        "paired",
        "first_brier",
        "full_brier",
        "baseline_brier",
        "delta",
    )
    if (
        tuple(row[k] for k in fields) != (2, 3, 0.5, 0.5, 0.25, 0)
        or row["inference"]["interval"] is not None
    ):
        raise ValueError("unexpected result for constructed follow-up")

    status = json.loads(
        invoke(
            folder,
            "release",
            "status",
            "--source",
            source,
            "--packet",
            packet,
            "--require-evidence",
            expected=1,
        )
    )
    check_status(status, inventory)
    if len(list(packet.iterdir())) != 6 or (packet / "review.json").exists():
        raise ValueError("unexpected handoff files")
    return {
        "mode": "local_rehearsal",
        "package_version": inventory["package_version"],
        "release_id": inventory["release_id"],
        "local_receipts": 6,
        "release_status_exit": 1,
        "state": status["state"],
        "checks": status["checks"],
        "pending": status["pending"],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--receipt",
        type=Path,
        help="reuse a local reproduction receipt for verification",
    )
    args = parser.parse_args(argv)
    try:
        with tempfile.TemporaryDirectory(prefix="upkeep-handoff-") as temp:
            report = exercise(Path(temp), SOURCE, args.receipt)
        print(json.dumps(report, sort_keys=True, indent=2))
    except (KeyError, TypeError, ValueError) as error:
        parser.error(str(error))
    except OSError:
        parser.error("unable to run the installed package or read a required file")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
