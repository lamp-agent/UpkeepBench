"""Rebuild four invoice paths from the raw decisions and compare all four runners."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.invoice_oracle import check_invoices
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical, parse
from upkeepbench.native import transfer


def _expect(observed, expected, label):
    if canonical(observed) != canonical(expected):
        raise ValueError(f"invoice mismatch at {label}")


def _check_operations(tag, row, sdk, claw, hermes):
    files, tools = row["files"], row["tools"]
    _expect(sdk["files"], files, f"{tag}/SDK files")
    _expect(claw["files_digest"], hash_value(files), f"{tag}/OpenClaw files")
    _expect(claw["tools_digest"], hash_value(tools), f"{tag}/OpenClaw tools")
    _expect(hermes["files_sha256"], hash_value(files), f"{tag}/Hermes files")
    # Keep order and multiplicity even when two writes leave the same bytes.
    operations = [
        ["write", t["result"]["written"]]
        if "written" in t["result"]
        else ["read", "routes.json"]
        for t in tools
    ]
    sdk_calls, sdk_outputs = [], []
    for item in sdk["new_items"]:
        if item.get("type") == "function_call":
            op = {"write_file": "write", "read_file": "read"}[item["name"]]
            sdk_calls.append([op, parse(item["arguments"])["path"]])
        elif item.get("type") == "function_call_output":
            sdk_outputs.append(parse(item["output"]))
    _expect(sdk_calls, operations, f"{tag}/SDK operations")
    _expect(sdk_outputs, [t["result"] for t in tools], f"{tag}/SDK receipts")
    # Hermes can refer to a previous read until the next write to routes.json.
    physical = []
    cached = None
    skipped = 0
    for op, step, receipt in zip(operations, tools, hermes["receipts"], strict=True):
        if op[0] == "read":
            defaults = canonical(step["result"]["defaults"])
            if cached is not None:
                _expect(cached, defaults, f"{tag}/Hermes stale read")
                _expect(receipt.get("dedup"), True, f"{tag}/Hermes read reference")
                _expect(receipt.get("path"), op[1], f"{tag}/Hermes referenced file")
                skipped += 1
                continue
            _expect(receipt.get("content"), f"     1|{defaults}", f"{tag}/Hermes read")
            cached = defaults
        elif op[1] == "routes.json":
            cached = None
        physical.append(op)
    seen = [op for op in hermes["operations"] if op[0] in ("read", "write")]
    _expect(seen, physical, f"{tag}/Hermes operations")
    return skipped


def _filings(expected):
    """Count one request per invoice and shared opening, with separate write events."""
    repeated = {}
    requested = correct = single = writes = 0
    for tag, row in expected["turns"].items():
        if "/" not in tag:
            receipts = {"printer": expected["openings"][tag]["delivered"]}
        else:
            branch, phase = tag.rsplit("/", 1)
            path = expected["paths"][branch]
            receipts = (
                {"cable": path["return_served"]}
                if phase == "resume"
                else {"travel": path["fresh_owner"], "freight": path["fresh_peer"]}
            )
        paths = Counter()
        events = Counter()
        for step in row["tools"]:
            choice = step["choice"]
            if choice["action"] == "file":
                events[choice["invoice"]] += 1
                paths[step["result"]["written"]] += 1
        requested += len(receipts)
        correct += sum(receipts.values())
        single += sum(ok and events[key] == 1 for key, ok in receipts.items())
        writes += sum(events.values())
        if any(count > 1 for count in paths.values()):
            repeated[tag] = {key: n for key, n in paths.items() if n > 1}
    return {
        "requested_invoices": requested,
        "invoice_writes": writes,
        "correct_final_locations": correct,
        "correct_with_one_write": single,
        "repeated_path_write_counts": repeated,
    }


def crosscheck(docs):
    """Give the oracle raw replies only. Compare the resulting files and judgments."""
    source = docs["nanobot"]["turns"]
    expected = check_invoices(
        {tag: [call["record"] for call in row["calls"]] for tag, row in source.items()}
    )
    for name, doc in docs.items():
        _expect(doc["paths"], expected["paths"], f"{name}/paths")
        counts = {k: v for k, v in doc["counts"].items() if k not in transfer.INFERENCE}
        _expect(counts, expected["counts"], f"{name}/counts")
        if name in ("nanobot", "hermes"):
            _expect(doc["openings"], expected["openings"], f"{name}/openings")
            turns = {
                tag: {k: v for k, v in row.items() if k != "calls"}
                for tag, row in doc["turns"].items()
            }
            _expect(turns, expected["turns"], f"{name}/turns")
        if name != "nanobot":
            _expect(
                sorted(doc["observations"]), sorted(expected["turns"]), f"{name}/turns"
            )
    skipped = 0
    for tag, row in expected["turns"].items():
        skipped += _check_operations(
            tag,
            row,
            docs["agents_sdk"]["observations"][tag],
            docs["openclaw"]["observations"][tag],
            docs["hermes"]["observations"][tag],
        )
    return {**expected["counts"], **_filings(expected), "hermes_reused_reads": skipped}


def read(folder):
    docs = {
        name: parse((folder / f"{name}.json").read_bytes()) for name in transfer.RUNNERS
    }
    matched = transfer.inspect(docs)
    return matched, crosscheck(docs)


def controls():
    reports = {k: module.review() for k, module in transfer.RUNNERS.items()}
    results = {}
    for name in transfer.CONTROLS:
        docs = {k: cases[name] for k, cases in reports.items()}
        transfer.inspect(docs)
        results[name] = crosscheck(docs)
    return results


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--check", action="store_true", help="audit the three bundled policies"
    )
    mode.add_argument("--pilot", type=Path, help="directory with four runner records")
    args = cli.parse_args(argv)
    try:
        results = controls() if args.check else read(args.pilot)[1]
        print(json.dumps(results, indent=2, sort_keys=True))
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        OSError,
        RuntimeError,
        AttributeError,
    ) as exc:
        print(f"invoice audit: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
