"""Replay two edits to one recorded weekly action sequence, without inference."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import audit_weekly, pilot_inventory, pilot_tables
from upkeepbench import joint
from upkeepbench.incidents.study import save
from upkeepbench.lab.guest import canonical, parse

SNAPSHOT = pilot_inventory.STUDIES / "audit/weekly-changes.json"
ARMS = ("recorded", "visit-first", "keep-skill", "both")


def edit(action, day, arm):
    """Change only existing field priority or the day 64 shared write."""
    if arm not in ARMS:
        raise ValueError("unknown edit")
    copy = deepcopy(action)
    if copy["action"] != "send" or "columns" not in copy:
        return copy
    if day == 64 and arm in ("keep-skill", "both"):
        if copy.get("today") != "plain":
            raise ValueError("expected an explicit one-week exception")
        del copy["columns"]
    elif arm in ("visit-first", "both"):
        for paths in copy["columns"]:
            paths.sort(key=lambda path: not path.startswith("visit."))
    return copy


def replay(source, arm):
    """Replay the decoded actions even when the model would now see different state."""
    actions = iter(
        (s["day"], edit(s["action"], s["day"], arm))
        for ep in source["episodes"]
        for s in ep["steps"]
    )

    def actor(packet):
        day, choice = next(actions, (None, None))
        if packet["day"] != day:
            raise ValueError("decision window changed")
        return choice

    run = joint.run(actor, cases=list(joint.CASES), cold=source["cold"])
    if next(actions, None) is not None:
        raise ValueError("unused decisions")
    if arm == "recorded" and canonical(run) != canonical(source):
        raise ValueError("unchanged actions did not reproduce the recording")
    return run


def envelope(ep):
    """Everything except the content of a delivery must stay the same."""
    return [{k: v for k, v in m.items() if k != "payload"} for m in ep["final"]["mail"]]


def compare(before, after, arm):
    if before["case"] != after["case"] or envelope(before) != envelope(after):
        raise ValueError("history or delivery schedule changed")
    edits = []
    for s, t in zip(before["steps"], after["steps"], strict=True):
        if (
            not s["valid"]
            or not t["valid"]
            or s["day"] != t["day"]
            or t["action"] != edit(s["action"], s["day"], arm)
        ):
            raise ValueError("unexpected decision change")
        if s["action"] != t["action"]:
            edits.append(s["day"])
    for a, b in zip(
        before["final"]["calendar"], after["final"]["calendar"], strict=True
    ):
        if any(a[k] != b[k] for k in ("day", "owner_expected", "peer_expected")):
            raise ValueError("recipient targets changed")
        for key in ("profile", "jobs", "receipts", "snapshot"):
            if a["state"][key] != b["state"][key]:
                raise ValueError(f"unexpected change in {key}")
    return edits


def faults(run):
    return {
        (ep["case"], tick["day"], role)
        for ep in run["episodes"]
        for tick in ep["final"]["calendar"]
        for role in ("owner", "peer")
        if not tick[role + "_ok"]
    }


def describe(source, run, arm, failed, original):
    checked = audit_weekly.crosscheck(run)
    if len(failed) != checked["incorrect_slots"]:
        raise ValueError("recipient counts disagree with mailbox")
    edits = Counter()
    for ep, trial in zip(source["episodes"], run["episodes"], strict=True):
        edits.update(map(str, compare(ep, trial, arm)))
    readers = {
        key: [
            ep["case"]
            for ep in run["episodes"]
            if not ep["final"]["probes"][key]["passed"]
        ]
        for key in ("classic", "scanner")
    }
    return {
        "record_digest": run["record_digest"],
        "edits_by_day": dict(edits),
        "summary": run["summary"],
        "mailbox": checked,
        "reader_failures": readers,
        "all_slots_correct": sorted(set(run["cases"]) - {c for c, _, _ in failed}),
        "passed": [ep["case"] for ep in run["episodes"] if ep["passed"]],
        "recovered": len(original - failed),
        "new_failures": [list(slot) for slot in sorted(failed - original)],
    }


def analyze(runs):
    errors = {arm: faults(runs[arm]) for arm in ARMS}
    arms = {
        arm: describe(runs["recorded"], runs[arm], arm, errors[arm], errors["recorded"])
        for arm in ARMS
    }
    # Each slot appears once, even when both route and content are wrong.
    slots = {
        (case, day, role)
        for case in joint.CASES
        for day in joint.SLOTS
        for role in ("owner", "peer")
    }
    if not set.union(*errors.values()) <= slots:
        raise ValueError("unexpected recipient slot")
    patterns = Counter(
        "".join("1" if slot in errors[arm] else "0" for arm in ARMS) for slot in slots
    )
    return {
        "schema": "upkeepbench.weekly-fixed-actions.v1",
        "protocol": runs["recorded"]["protocol"],
        "recording": "studies/joint-v0.20/large.json",
        "arms": arms,
        "failure_bit_order": list(ARMS),
        "failure_patterns": dict(patterns),
    }


def execute():
    _, _, source = pilot_tables.load_panel(
        pilot_inventory.STUDIES, "large", "joint", pilot_inventory.weights()["large"]
    )
    runs = {arm: replay(source, arm) for arm in ARMS}
    return runs, analyze(runs)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument(
        "--check",
        action="store_true",
        help="compare all four replays to the saved counts",
    )
    mode.add_argument("--out", type=Path, help="save counts in a new JSON file")
    cli.add_argument(
        "--html", type=Path, help="write two offline viewers to a new directory"
    )
    args = cli.parse_args(argv)
    try:
        runs, result = execute()
        if args.check:
            if canonical(parse(SNAPSHOT.read_bytes())) != canonical(result):
                raise ValueError("fixed-action results changed")
            print(
                "All four weekly replays agree with the recorded counts and mailbox checks."
            )
        elif args.out:
            save(args.out, result)
        else:
            print(json.dumps(result, indent=2, sort_keys=True))
        if args.html:
            from scripts.weekly_demo import changes_pages

            args.html.mkdir(parents=True)
            for name, page in changes_pages(runs):
                with (args.html / name).open("x", encoding="utf8", newline="\n") as out:
                    out.write(page)
    except (*pilot_inventory.ERRORS, pilot_inventory.Missing) as exc:
        cli.error(str(exc) or "missing weekly recording")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
