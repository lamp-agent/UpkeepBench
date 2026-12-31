"""Check service decisions and deliveries against a separate order specification."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.order_oracle import check_order
from upkeepbench import services
from upkeepbench.autonomy import pilot, study
from upkeepbench.lab.guest import canonical, parse

REFERENCE = ROOT / "studies/autonomy-v0.14/all.json"


def _expect(actual, expected, key):
    if canonical(actual) != canonical(expected):
        raise ValueError(f"order audit differs at {key}")


def _fields(row, expected, key):
    for field, value in expected.items():
        _expect(row[field], value, key + "/" + field)


def _receipt(receipt, expected, used, goal, ok, key):
    # Use the handwritten business receipts, including the selected wrong
    # output on a failure. A missing delivery has no receipt body.
    _fields(
        receipt,
        {"expected": expected[goal], "output": expected.get(used), "correct": ok},
        key,
    )


def crosscheck(report):
    """Only the case and chosen actions reach the separate specification."""
    counts = defaultdict(Counter)
    seen = set()
    catalog = {}
    for row in report["episodes"]:
        case = row["case"]
        if case in seen:
            raise ValueError(f"duplicate history {case}")
        seen.add(case)
        service, history, _, cue, _ = case.split("/")
        actions = [[call["action"] for call in s["calls"]] for s in row["steps"]]
        check = check_order(case, actions)
        if service not in catalog:
            catalog[service] = services.definition(service)["expected"]
        receipts = catalog[service]
        for i, (step, spec) in enumerate(
            zip(row["steps"], check["steps"], strict=True)
        ):
            key = f"{case}/day-{spec['day']}"
            observed = dict(step, calls=len(step["calls"]))
            _fields(observed, {k: v for k, v in spec.items() if k != "delivered"}, key)
            _expect(step["observation"]["saved"], spec["before"], key + "/saved")
            _receipt(
                step["receipt"],
                receipts[i],
                spec["today"],
                spec["goal"],
                spec["delivered"],
                key,
            )
        final = check["final"]
        _receipt(
            row["final"],
            receipts[2],
            final["used"],
            final["goal"],
            final["correct"],
            case + "/day-30",
        )
        _fields(row["metrics"], check["metrics"], case)
        _expect(row["passed"], check["passed"], case + "/passed")
        group = counts[cue]
        group.update({k: int(v) for k, v in check["metrics"].items()})
        group["passed"] += check["passed"]
        group["episodes"] += 1
        first, second = check["steps"]
        if history in ("drift-a", "drift-b"):
            group["drift"] += 1
            group["drift_checked"] += first["read"] or first["asked"]
            group["drift_corrected"] += first["repaired"]
        if history == "return":
            group["sync_changed"] += second["sync_changed"]
            group.update({k: int(v) for k, v in check["sync"].items()})
    grouped = report["summary"]["by_cue"]
    if not seen or grouped.keys() != counts.keys():
        raise ValueError("empty or inconsistent cue groups")
    for cue, group in counts.items():
        _fields(grouped[cue], group, f"summary/{cue}")
    return dict(counts)


def check_panel(folder, summary):
    """Audit the exact four recordings used in a paired model table."""
    histories = {}
    for key in ("all", "repeat", "reverse", "rotate"):
        data = (folder / f"{key}.json").read_bytes()
        _expect(sha256(data).hexdigest(), summary["files"][key], key)
        report = pilot.inspect(parse(data))
        audited = crosscheck(report)
        histories[key] = report["episodes"]
        groups = summary["runs"][key]["by_cue"]
        for cue, group in audited.items():
            _fields(groups[cue], group, f"{key}/{cue}")
    return histories


def controls():
    service_checks = services.audit()
    reference = parse(REFERENCE.read_bytes())
    _expect(reference["protocol"], study.protocol_digest(), "version")
    _expect(sorted(reference["policies"]), sorted(study.POLICIES), "policies")
    counts = Counter()
    for name, expected in reference["policies"].items():
        report = study.run(policy=name, selection={"panel": "all"})
        _expect(report["summary"], expected, name)
        for group in crosscheck(report).values():
            counts.update(group)
    _expect(counts["episodes"], 8 * 12 * 3 * 14, "control count")
    return {"reference_receipts": service_checks["receipts"], **counts}


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--check", action="store_true", help="check the eight published policies"
    )
    mode.add_argument("--pilot", type=Path, help="audit a local model recording")
    mode.add_argument("--run", type=Path, help="audit an exported service run")
    args = cli.parse_args(argv)
    try:
        if args.check:
            result = controls()
        else:
            inspect = pilot.inspect if args.pilot else study.inspect
            result = crosscheck(inspect(parse((args.run or args.pilot).read_bytes())))
        print(json.dumps(result, indent=2, sort_keys=True))
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        OSError,
        RuntimeError,
        AttributeError,
    ) as exc:
        print(f"order audit: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
