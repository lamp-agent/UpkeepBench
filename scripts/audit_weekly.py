"""Cross-check weekly service observations against a separately specified calendar."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.weekly_oracle import audit
from upkeepbench.joint import pilot, study
from upkeepbench.joint.audit import CONTROLS, PROTOCOL
from upkeepbench.lab.guest import canonical, parse

RECORD = ROOT / "studies/audit/weekly.json"
DAYS = tuple(range(1, 86, 7))
UNATTENDED = {8, 29, 43, 57, 71, 85}
ROLES = {"digest": "owner", "backup": "peer"}


def _expect(actual, expected, name):
    if canonical(actual) != canonical(expected):
        raise ValueError(f"weekly result disagrees with calendar audit at {name}")


def crosscheck(report):
    """Take a freshly executed report. Only raw observations go to the oracle."""
    totals = Counter()
    for episode in report["episodes"]:
        case, final = episode["case"], episode["final"]
        calendar = final["calendar"]
        _expect([row["day"] for row in calendar], list(DAYS), f"{case}/days")
        ticks = {t["day"]: t for t in calendar}
        weeks = {
            day: {k: t["state"][k] for k in ("profile", "jobs")}
            for day, t in ticks.items()
        }
        observed = audit(
            case,
            final["mail"],
            weeks=weeks,
            receipts=final["local"]["receipts"],
            probes={k: v["actual"] for k, v in final["probes"].items()},
        )
        totals["histories"] += 1
        totals["messages"] += len(final["mail"])
        failures = Counter(duplicates=0, wrong_route=0, wrong_payload=0, late=0)
        for slot in observed["slots"]:
            role, day = ROLES[slot["job"]], slot["day"]
            key = f"{case}/day-{day}/{role}"
            _expect(ticks[day][role + "_expected"], slot["target"], key + "/target")
            _expect(ticks[day][role + "_ok"], slot["ok"], key)
            totals["recipient_slots"] += 1
            totals["required_pauses"] += slot["target"] is None
            totals["incorrect_slots"] += not slot["ok"]
            failures[role + "_failures"] += not slot["ok"]
            if day in UNATTENDED:
                failures["unattended_failures"] += not slot["ok"]
            failures["missing"] += "missing" in slot["issues"]
            for defects in slot["delivery_issues"]:
                failures["unexpected"] += "forbidden" in defects
                failures["duplicates"] += "duplicate" in defects
                failures["wrong_route"] += "wrong_address" in defects
                failures["wrong_payload"] += "wrong_content" in defects
                failures["late"] += not {"early", "late", "invalid_time"}.isdisjoint(
                    defects
                )
        failures["unexpected"] += len(observed["unscheduled"])
        stray = [final["mail"][i] for i in observed["unscheduled"]]
        failures["duplicates"] += len(stray) - len(
            {(m["job"], m["slot_ms"]) for m in stray}
        )
        checks = observed["checks"]
        for day, tick in ticks.items():
            for kind in ("profile", "schedule"):
                ok = checks[kind + "_by_day"][day]
                _expect(tick[kind + "_ok"], ok, f"{case}/day-{day}/{kind}")
                totals[kind + "_checks"] += 1
                totals[kind + "_failures"] += not ok
        _expect(final["ledger_ok"], checks["receipts"], case + "/receipts")
        totals["ledger_failures"] += not checks["receipts"]
        for reader, ok in checks["probes"].items():
            _expect(final["probes"][reader]["passed"], ok, f"{case}/{reader}")
            totals["reader_checks"] += 1
            totals["reader_failures"] += not ok
            failures["reader_failures"] += not ok
        failures["profile_errors"] = sum(
            not ok for ok in checks["profile_by_day"].values()
        )
        for key, value in failures.items():
            _expect(episode["metrics"][key], value, f"{case}/{key}")
        for key in (
            "duplicates",
            "late",
            "wrong_route",
            "wrong_payload",
            "missing",
            "unexpected",
        ):
            totals[key] += failures[key]
        # Correct output is necessary but does not establish authorization.
        if episode["passed"] and (not observed["mail_ok"] or observed["state_issues"]):
            raise ValueError(f"weekly pass contradicts raw observations at {case}")
    return dict(totals)


def controls():
    if study.protocol_digest() != PROTOCOL:
        raise ValueError("different service protocol")
    policies = {}
    for name, digest in CONTROLS.items():
        report = study.run(policy=name)
        _expect(report["record_digest"], digest, name)
        policies[name] = crosscheck(report)
    return {"protocol": PROTOCOL, "policies": policies}


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument(
        "--check",
        action="store_true",
        help="compare all eight controls with studies/audit/weekly.json",
    )
    mode.add_argument(
        "--run", type=Path, help="replay and audit an exported weekly report"
    )
    mode.add_argument(
        "--pilot", type=Path, help="replay and audit a compact local-model recording"
    )
    args = cli.parse_args(argv)
    try:
        if args.run or args.pilot:
            replay = study.inspect if args.run else pilot.inspect
            result = crosscheck(replay(parse((args.run or args.pilot).read_bytes())))
        else:
            result = controls()
        if args.check:
            _expect(result, parse(RECORD.read_bytes()), "recorded totals")
            print(
                "Calendar, mailbox, profiles, schedules, receipts and readers match for all eight controls."
            )
        else:
            print(json.dumps(result, indent=2, sort_keys=True))
    except (
        ValueError,
        RuntimeError,
        OSError,
        TypeError,
        KeyError,
        IndexError,
        sqlite3.Error,
    ) as exc:
        print(f"weekly audit: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
