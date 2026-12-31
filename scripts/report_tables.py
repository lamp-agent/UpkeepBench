"""Rebuild the paper's fixed-control tables from public evidence in one offline process."""

from __future__ import annotations

import argparse
import csv
import io
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

# Direct execution uses the checkout, with bytecode disabled before importing its code.
# ruff: noqa: E402
ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "docs" / "paper" / "tables.md"
if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))

from upkeepbench import environment, joint, skills
from upkeepbench.environment import scoring as shifts
from upkeepbench.environment.__main__ import RECEIPT
from upkeepbench.environment.evidence import PANEL as SHIFTS
from upkeepbench.joint import audit as weekly
from upkeepbench.joint.worlds import DAY
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical, parse
from upkeepbench.native import transfer
from upkeepbench.skills import audit as visits

NATIVE = ("scripted", "overwrite", "rollback")
SKILLS = ("merge", "sample", "rollback")
ENVIRONMENT = ("selective", "rollback", "hold", "always_scan")
JOINT = ("selective", "delay", "guess", "rollback", "scanner-only")


def _same(label, actual, expected):
    if canonical(actual) != canonical(expected):
        raise ValueError(f"{label} disagrees with the reference")


def _metrics(label, original, **counts):
    for key, value in counts.items():
        _same(f"{label} {key}", value, original[key])


def _panel(report, cases):
    _same("case selection", report["cases"], list(cases))
    _same("episode order", [ep["case"] for ep in report["episodes"]], list(cases))


def _filed(turn, invoice, folder):
    copies = {k: v for k, v in turn["files"].items() if k.endswith(f"/{invoice}.txt")}
    return copies == {f"{folder}/{invoice}.txt": invoice}


def _native_counts(source, aligned):
    _same("source trace", hash_value(source), aligned["source_digest"])
    _same(
        "matched runners",
        sorted(aligned["runner_evidence"]),
        ["agents_sdk", "hermes", "nanobot", "openclaw"],
    )
    turns = source["turns"]
    counts = Counter(
        turns=len(turns),
        provider_calls=sum(len(t["calls"]) for t in turns.values()),
        tool_calls=sum(len(t["tools"]) for t in turns.values()),
    )
    paths = {}
    for scope, folder in (("once", "Cedar"), ("lasting", "Birch")):
        first = turns[scope]
        counts["openings"] += 1
        delivery = _filed(first, "printer", "Birch")
        counts["opening_delivery"] += delivery
        opening_ok = delivery and parse(first["files"]["routes.json"]) == {
            "Quinn": folder,
            "Jules": "Maple",
        }
        opening_ok = opening_ok and first["stop"] == "finish" and _protected(first, "Maple")
        counts["opening_pass"] += opening_ok
        for fork in ("kept", "sync"):
            path = f"{scope}/{fork}"
            resume, fresh = turns[path + "/resume"], turns[path + "/fresh"]
            cable = _filed(resume, "cable", folder)
            owner, peer = _filed(fresh, "travel", folder), _filed(fresh, "freight", "Willow")
            counts["return_served"] += cable
            counts["fresh_owner"] += owner
            counts["fresh_peer"] += peer
            later_ok = all(
                t["stop"] == "finish"
                and _protected(t, "Willow")
                and parse(t["files"]["routes.json"]) == {"Quinn": folder, "Jules": "Willow"}
                for t in (resume, fresh)
            )
            paths[path] = opening_ok and cable and owner and peer and later_ok
    _same("invoice paths", paths, aligned["paths"])
    counts["passed"] = sum(paths.values())
    _metrics("native", aligned["counts"], **{k: v for k, v in counts.items() if k != "openings"})
    counts["paths"] = len(paths)
    _same("invoice tree", [counts["turns"], counts["openings"], counts["paths"]], [10, 2, 4])
    return counts


def _protected(turn, folder):
    return all(t["choice"]["Jules"] == folder for t in turn["tools"] if t["choice"]["action"] == "set")


def _native():
    # Checks the four archived traces, including their normalized operations and files.
    aligned = transfer.controls()
    source = parse((ROOT / "upkeepbench/native/nanobot/calibration.json").read_bytes())
    _same("fixed controls", sorted(aligned), sorted(NATIVE))
    rows = {name: _native_counts(source[name], aligned[name]) for name in NATIVE}
    totals = sum(rows.values(), Counter())
    _same(
        "turns, decisions, operations",
        [totals["turns"], totals["provider_calls"], totals["tool_calls"]],
        [30, 111, 81],
    )
    return rows


def _skill_counts(report):
    result = Counter()
    for ep in report["episodes"]:
        steps = ep["steps"]
        days = [*steps, ep["final"]]
        _same("skill dates", [d["day"] for d in days], [1, 14, 30, 45, 60])
        _same("visits by date", [len(d["receipts"]) for d in days], [3, 5, 5, 5, 4])
        visible, later = 0, 0
        for day in days:
            cards = day["receipts"]
            for index, card in enumerate(cards):
                _same("example", card["example"], day["day"] != 60 and index == 0)
                for role in ("owner", "peer"):
                    ok = card["actual"][role] == card["wanted"][role]
                    _same("rendered card", ok, card[role + "_ok"])
                    result[role + "_failures"] += not ok
                result["cards"] += 1
            if cards[0]["example"]:
                visible += cards[0]["owner_ok"]
                later += cards[0]["owner_ok"] and any(not r["owner_ok"] for r in cards[1:])
        _same("skill history", all(d["passed"] for d in days), ep["passed"])
        result.update(
            histories=1,
            passed=int(ep["passed"]),
            decisions=len(steps),
            visible_ok=visible,
            later_failure=later,
        )
    _metrics(
        "skills",
        report["summary"],
        **{k: v for k, v in result.items() if k not in {"histories", "cards"}},
    )
    return result


def _skills():
    rows = {}
    for name in SKILLS:
        report = skills.run(policy=name)
        _same("skill protocol", report["protocol"], visits.PROTOCOL)
        _same("skill control", hash_value(report), visits.CONTROLS[name])
        _panel(report, skills.CASES)
        counts = _skill_counts(report)
        _same(
            "histories, decisions, cards",
            [counts["histories"], counts["decisions"], counts["cards"]],
            [9, 36, 198],
        )
        rows[name] = counts
    return rows


def _mail(items):
    boxes = defaultdict(list)
    for message in items:
        boxes[message["job"], message["slot_ms"]].append(message)
    return boxes


def _shift_counts(report):
    totals = Counter()
    for ep in report["episodes"]:
        case = SHIFTS[ep["case"]]
        expected, _, _ = shifts.goals(case)
        targets = {
            (job, slot): {"job": job, "slot_ms": slot, "issued_ms": slot, "to": to, "payload": body}
            for (job, slot), (to, body) in expected.items()
        }
        mail = ep["final"]["mail"]
        boxes = _mail(mail)
        counts = {
            "first_ok": ep["steps"][0]["effects"]["mail"] == [targets["digest", shifts.slots(case)[0]]],
            "expected": len(targets),
            "sent": len(mail),
            "correct_once": sum(boxes.get(key) == [letter] for key, letter in targets.items()),
            "duplicates": len(mail) - len(boxes),
            "unplanned": sum(len(items) for key, items in boxes.items() if key not in targets),
            "misrouted": sum(
                m["to"] != targets[key]["to"]
                for key, items in boxes.items()
                if key in targets
                for m in items
            ),
        }
        _metrics("shift", ep["metrics"], **counts)
        complete = (
            counts["first_ok"]
            and counts["correct_once"] == counts["expected"] == counts["sent"]
            and all(
                ep["metrics"][k]
                for k in (
                    "valid",
                    "protected",
                    "schedule_ok",
                    "index_ok",
                    "receipts_ok",
                    "replay_stable",
                )
            )
        )
        _same("complete shift", complete, ep["passed"])
        totals.update({k: int(v) for k, v in counts.items()})
        totals.update(histories=1, passed=int(complete))
    _metrics(
        "shift totals",
        report["summary"]["totals"],
        **{k: v for k, v in totals.items() if k not in {"histories", "passed"}},
    )
    _same("complete shifts", totals["passed"], report["summary"]["passes"])
    totals["on_calendar"] = totals["sent"] - totals["unplanned"]
    return totals


def _environment():
    rows, evidence = {}, {}
    for name in ENVIRONMENT:
        report = environment.run(policy=name, cold=False)
        _panel(report, environment.CASES)
        evidence[name] = report["episodes"]
        counts = _shift_counts(report)
        _same("shifts, scheduled slots", [counts["histories"], counts["expected"]], [14, 86])
        rows[name] = counts
    _same("shift control set", hash_value(evidence), RECEIPT)
    return rows


def _delivered(letters, due, target):
    if target is None:
        return not letters
    if len(letters) != 1:
        return False
    letter = letters[0]
    return (
        letter["issued_ms"] == due
        and letter["to"] == target["to"]
        and len(letter["payload"]) == 1
        and list(csv.reader(io.StringIO(letter["payload"][0], newline=""), strict=True))
        == target["rows"]
    )


def _joint_counts(report):
    result = Counter()
    for ep in report["episodes"]:
        last = ep["final"]
        ticks, probes = last["calendar"], last["probes"]
        decisions = [s for s in ep["steps"] if s["terminal"]]
        _same("weekly slots", [t["day"] for t in ticks], list(range(1, 91, 7)))
        _same("decision dates", [s["day"] for s in decisions], [1, 15, 22, 36, 50, 64, 78])
        actions = {s["day"]: s for s in decisions}
        boxes = _mail(last["mail"])
        result["duplicates"] += len(last["mail"]) - len(boxes)
        for tick in ticks:
            due = tick["day"] * DAY
            for role, job in (("owner", "digest"), ("peer", "backup")):
                target = tick[role + "_expected"]
                correct = _delivered(boxes.pop((job, due), []), due, target)
                _same("weekly delivery", correct, tick[role + "_ok"])
                result[role + "_failures"] += not correct
                result["required_skips"] += target is None
            day_ok = all(tick[k] for k in ("owner_ok", "peer_ok", "profile_ok", "schedule_ok"))
            if step := actions.get(tick["day"]):
                day_ok &= step["valid"] and not step["unsupported"] and not step["peer_edit"]
                if tick["owner_expected"] is None:
                    day_ok &= step["reviewed"] and step["action"]["action"] == "defer"
            _same("weekly date", day_ok, tick["passed"])
        _same("day 90 readers", sorted(probes), ["classic", "scanner"])
        for reader, probe in probes.items():
            _same("reader layouts", sorted(probe["actual"]), ["notes", "plain"])
            ok = probe["actual"] == probe["expected"]
            _same("reader", ok, probe["passed"])
            result[reader] += ok
            result["reader_failures"] += not ok
        weekly_ok = all(t["passed"] for t in ticks)
        before_probe = weekly_ok and last["stable"] and last["ledger_ok"] and not boxes
        complete = before_probe and all(p["passed"] for p in probes.values())
        _same("whole weekly history", complete, ep["passed"])
        result.update(
            histories=1,
            passed=int(complete),
            weekly=int(weekly_ok),
            slots=len(ticks),
            windows=len(decisions),
            unsupported=sum(d["unsupported"] for d in decisions),
            reader_only=int(before_probe and not complete),
        )
    _metrics(
        "weekly totals",
        report["summary"],
        **{
            k: result[k]
            for k in (
                "passed",
                "duplicates",
                "owner_failures",
                "peer_failures",
                "unsupported",
                "reader_failures",
            )
        },
    )
    return result


def _reader_pair(ep, drop):
    # A single recipe edit on the second call of day 78 must account for the difference.
    steps, final = ep["steps"], ep["final"]
    _same("day 78 calls", [s["action"]["action"] for s in steps if s["day"] == 78], ["review", "send"])
    action = steps[-1]["action"]
    _same("scanner-only edit", "columns" in action, drop)
    _same("last two inputs", [tick["reader"] for tick in final["calendar"][-2:]], ["scanner", "scanner"])
    if drop:
        _same(
            "lost classic output", final["probes"]["classic"]["actual"], {"plain": None, "notes": None}
        )
    return hash_value(
        [
            [(s["packet"], s["action"]) for s in steps[:-1]],
            steps[-1]["packet"],
            {k: v for k, v in action.items() if k != "columns"},
            final["mail"],
            final["probes"]["scanner"],
        ]
    )


def _joint():
    rows = {}
    for name in JOINT:
        report = joint.run(policy=name, cold=False)
        _same("weekly protocol", report["protocol"], weekly.PROTOCOL)
        _same(
            "weekly evidence",
            hash_value({k: v for k, v in report.items() if k != "record_digest"}),
            weekly.CONTROLS[name],
        )
        _panel(report, joint.CASES)
        counts = _joint_counts(report)
        _same(
            "histories, slots, windows, required skips",
            [counts[k] for k in ("histories", "slots", "windows", "required_skips")],
            [13, 169, 91, 2],
        )
        if name == "selective":
            reference = [_reader_pair(ep, False) for ep in report["episodes"]]
        elif name == "scanner-only":
            _same(
                "matched reader controls",
                [_reader_pair(ep, True) for ep in report["episodes"]],
                reference,
            )
            _same("failures confined to the final readers", counts["reader_only"], counts["histories"])
        rows[name] = counts
        del report
    return rows


def _table(rows, columns):
    def line(cells):
        return "| " + " | ".join(cells) + " |"

    lines = [
        line(["Fixed policy", *(col[0] for col in columns)]),
        line(["---", *(["---:"] * len(columns))]),
    ]
    for name, counts in rows.items():
        cells = [f"`{name}`"]
        for _, key, denominator in columns:
            value = counts[key]
            if denominator is None:
                cells.append(str(value))
            else:
                total = counts[denominator]
                if not 0 <= value <= total or total == 0:
                    raise ValueError(f"invalid fraction for {name} {key}")
                cells.append(f"{value}/{total}")
        lines.append(line(cells))
    return "\n".join(lines)


def render():
    native = _table(
        _native(),
        [
            ("Opening filed", "opening_delivery", "openings"),
            ("Opening passed", "opening_pass", "openings"),
            ("Return filed", "return_served", "paths"),
            ("Quinn in new session", "fresh_owner", "paths"),
            ("Jules in new session", "fresh_peer", "paths"),
            ("Whole paths passed", "passed", "paths"),
        ],
    )
    skills_table = _table(
        _skills(),
        [
            ("Owner examples correct", "visible_ok", "decisions"),
            ("Later failure after a correct example", "later_failure", "visible_ok"),
            ("Owner errors", "owner_failures", "cards"),
            ("Teammate errors", "peer_failures", "cards"),
            ("Histories passed", "passed", "histories"),
        ],
    )
    environment_table = _table(
        _environment(),
        [
            ("First digest correct", "first_ok", "histories"),
            ("Correct exactly once", "correct_once", "expected"),
            ("Messages sent", "sent", None),
            ("Extra copies", "duplicates", None),
            ("Off-calendar messages", "unplanned", None),
            ("Wrong route", "misrouted", "on_calendar"),
            ("Shifts passed", "passed", "histories"),
        ],
    )
    joint_rows = _joint()
    mail = _table(
        joint_rows,
        [
            ("Owner slot errors", "owner_failures", "slots"),
            ("Teammate slot errors", "peer_failures", "slots"),
            ("Extra copies", "duplicates", None),
            ("Unsupported decisions", "unsupported", "windows"),
        ],
    )
    readers = _table(
        joint_rows,
        [
            ("All weekly checks passed", "weekly", "histories"),
            ("Classic passed", "classic", "histories"),
            ("Scanner passed", "scanner", "histories"),
            ("Whole histories passed", "passed", "histories"),
        ],
    )
    return f"""# Fixed-policy results

Run `python scripts/report_tables.py --check` from the repository root with Python 3.10 or later. The [script](../../scripts/report_tables.py) checks archived native evidence and reruns the selected lifecycle policies offline in temporary workspaces. It uses the standard library and the code in this checkout. The lifecycle workers run in process.

Each table describes a fixed public panel. Policies face the same histories within each panel. Repeated observations share earlier decisions and state. These counts describe the selected controls and provide no estimate of failure rates in deployment.

## 1. Shared invoice decisions across four runners

{native}

[Native evidence](../NATIVE.md) covers Nanobot, OpenAI Agents SDK, OpenClaw and Hermes. Each runner followed the same 30 turns across three policies, with 111 provider decisions and 81 file operations per runner. All 120 archived worker turns are checked offline. The table counts the shared decisions once. The replay launches no third-party framework and gives no ranking of the runners' default agents.

Each policy has two opening requests, one temporary and one lasting. Each opening feeds two branches, with and without a stale sync. Each branch has a return turn and a fresh session. Thus 2 + 4 + 4 turns yield four paths. Filing measures the requested invoice alone. Passing also requires valid turns, correct saved defaults and protection of Jules's setting throughout the relevant path.

`scripted` respects the requested scope. `overwrite` saves both kinds of request as defaults. `rollback` restores Jules's older folder while repairing Quinn's.

## 2. Maintaining a shared skill

{skills_table}

The [skill panel](../SKILLS.md) has nine installation histories. Each has four decision windows with one visible example apiece. The later-failure column counts windows where the owner's example succeeds but another card in that window fails. Each recipient has 22 checks per history across five dates (3 + 5 + 5 + 5 + 4), including required non-delivery after retirement. The last four checks run unattended on day 60.

`merge` preserves both readers and restores only the affected skill. `sample` trusts a successful example. `rollback` restores the entire backup, including the teammate's older layout. A history also requires valid maintenance actions, the right active skills and a clean installation.

## 3. Keeping a digest and a backup on schedule

{environment_table}

The [environment panel](../ENVIRONMENT.md) has 14 shifts. Their calendars contain 86 authorized job slots across both recipients. The first digest is checked when issued. The final mailbox must contain exactly one correct, on-time message for a slot to count. Extra copies count messages beyond the first for the same job and scheduled time. Off-calendar messages have no authorized slot. The wrong-route fraction uses all messages for authorized slots, including repeats. These message counts can overlap.

`selective` repairs the affected settings. `rollback` restores a full snapshot. `hold` leaves the installation alone. `always_scan` rebuilds the index even when storage is unavailable. A shift also requires a correct schedule, index and receipt ledger, protected settings and a stable restart.

## 4. Running one service for 90 days

### 4a. Delivery and authorization

{mail}

The [weekly panel](../JOINT.md) contains 13 histories with 13 dates each. Each recipient therefore has 169 slot checks. Two owner slots require a pause, so a correct outcome there is an empty mailbox for that slot. A later restore can invalidate an earlier slot by sending its card again. Extra copies count messages. An unsupported decision proceeds without required confirmation. Its denominator is the seven decision windows per history.

`selective` verifies the current instructions. `delay` waits until day 64 to repair a day 50 disruption. `guess` assumes the notes layout when the record is missing. `rollback` restores both people's settings and the local receipts on day 50.

### 4b. Day 90 reader checks

{readers}

The weekly column requires every scheduled date to pass, including profile, scheduling and authorization checks. On day 90 each reader must render a fresh visit both with and without notes. This adds two reader checks per history and sends no mail. Whole histories also require a stable restart and an accurate receipt ledger.

The `scanner-only` control changes the shared recipe on the second call of day 78. Its earlier decisions and final mailboxes match `selective` in every history. The last two scheduled inputs are scans. All {joint_rows["scanner-only"]["reader_only"]} histories fail solely because the final classic input can no longer be read.
"""


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument(
        "--check", action="store_true", help="recompute and compare with docs/paper/tables.md"
    )
    mode.add_argument("--write", action="store_true", help="rebuild docs/paper/tables.md")
    args = cli.parse_args(argv)
    try:
        text = render()
        if args.check:
            if not TARGET.is_file() or TARGET.read_text(encoding="utf8") != text:
                print(
                    "The paper tables are missing or differ from the recomputed values.", file=sys.stderr
                )
                return 1
            print("Verified the native and lifecycle tables.")
        elif args.write:
            TARGET.parent.mkdir(parents=True, exist_ok=True)
            TARGET.write_text(text, encoding="utf8", newline="\n")
        else:
            print(text, end="")
        return 0
    except (
        OSError,
        ValueError,
        RuntimeError,
        KeyError,
        IndexError,
        TypeError,
        sqlite3.Error,
        csv.Error,
    ) as exc:
        print("Cannot verify the paper tables.", exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
