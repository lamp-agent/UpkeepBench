"""Collect local decisions once per occurrence. Reconstruct every delivery offline."""

from __future__ import annotations

import argparse
import re
import sys
from hashlib import sha256
from pathlib import Path
from time import perf_counter

from ..incidents.study import save
from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from ..memory.runner import digest
from ..watch.collect import check_server, request
from . import prompts, study
from .worlds import select

SCHEMA = "upkeepbench.autonomy.pilot/1"
DEVICES = ("cpu", "cuda", "metal", "other")
PANELS = ("calibration", "extension", "all")


def protocol():
    return hash_value(
        {
            "service": study.protocol_digest(),
            "wire": sha256(
                Path(prompts.__file__).read_text(encoding="utf8").encode()
            ).hexdigest(),
            "schema": SCHEMA,
        }
    )


def plan(panel="calibration", reverse=False, rotation=0):
    if panel not in PANELS or type(reverse) is not bool or type(rotation) is not int:
        raise ValueError("unknown panel or option order")
    selection = {
        **study.PANEL,
        "panel": panel,
        "menu": "reverse" if reverse else "standard",
        "rotations": [rotation],
    }
    size = len(select(**selection))
    return {
        "schema": SCHEMA,
        "protocol": protocol(),
        "episodes": size,
        "selection": selection,
        "seed": prompts.SEED,
        "tokens_per_call": prompts.LIMIT,
        "min_calls": size * 2,
        "max_calls": size * 6,
    }


def validate_identity(value):
    if (
        not isinstance(value, dict)
        or set(value) != {"server", "weights_sha256", "device"}
        or not isinstance(value["server"], str)
        or not value["server"].strip()
        or value["device"] not in DEVICES
        or not isinstance(value["weights_sha256"], str)
        or not re.fullmatch("[a-f0-9]{64}", value["weights_sha256"])
    ):
        raise ValueError("expected server build, device and weights digest")


def validate_plan(value):
    if not isinstance(value, dict):
        raise TypeError("no pilot design")
    chosen = value["selection"]
    expected = plan(
        chosen["panel"], chosen["menu"] == "reverse", chosen["rotations"][0]
    )
    if canonical(expected) != canonical(value):
        raise ValueError("pilot protocol or selection differs")


def assemble(design, identity, take, progress=None):
    """Only the public request reaches the decision function."""
    validate_identity(identity)
    validate_plan(design)
    records = []

    def actor(packet):
        body = prompts.payload(packet)
        expected = hash_value(body)
        pair = take(len(records), body)
        if (
            not isinstance(pair, dict)
            or set(pair) != {"request", "reply"}
            or pair["request"] != expected
        ):
            raise ValueError("request differs from service history")
        action = prompts.decode(pair["reply"], packet)
        usage = pair["reply"]["usage"]
        if (
            not usage["prompt_tokens"]
            or (pair["reply"]["content"] and not usage["completion_tokens"])
            or usage["prompt_tokens"] + usage["completion_tokens"] > 8192
        ):
            raise ValueError("inconsistent token counts for a local model reply")
        records.append(pair)
        return action

    report = study.run(actor, selection=design["selection"], progress=progress)
    if protocol() != design["protocol"]:
        raise ValueError("pilot changed during run")
    usage = {
        k: sum(row["reply"]["usage"][k] for row in records) for k in prompts.FIELDS
    }
    content = {
        "design": design,
        "identity": identity,
        "records": records,
        "result_sha256": hash_value(report),
        "usage": usage,
        "summary": report["summary"],
    }
    return {**content, "digest": hash_value(content)}, report


def inspect(doc):
    """Replay the exact path from raw replies, independent of a live server."""
    try:
        if not isinstance(doc, dict) or not isinstance(doc.get("records"), list):
            raise TypeError("missing pilot replies")
        rows = doc["records"]

        def stored(index, body):
            if index >= len(rows):
                raise ValueError("incomplete sequence of replies")
            return rows[index]

        expected, run = assemble(doc["design"], doc["identity"], stored)
        if canonical(expected) != canonical(doc):
            raise ValueError("pilot does not match the replay")
        return run
    except (KeyError, IndexError, TypeError, AttributeError, RecursionError) as exc:
        raise ValueError("malformed pilot") from exc


def _call(port, body):
    start = perf_counter()
    data = request(port, body)
    elapsed = round((perf_counter() - start) * 1000)
    if len(data["choices"]) != 1:
        raise ValueError("expected one completion")
    choice = data["choices"][0]
    return {
        "content": choice["message"]["content"],
        "finish": choice["finish_reason"],
        "usage": {
            "prompt_tokens": data["usage"]["prompt_tokens"],
            "completion_tokens": data["usage"]["completion_tokens"],
            "elapsed_ms": elapsed,
        },
    }


def _write(path, value):
    with path.open("x", encoding="utf8", newline="\n") as out:
        out.write(canonical(value) + "\n")


def collect(design, weights, port, device, work, out, *, progress=None):
    """Resume only an unbroken prefix from a named directory. Repeats use a new one."""
    if out.exists():
        raise FileExistsError(out)
    validate_plan(design)
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("invalid loopback port")
    weights = weights.resolve(strict=True)
    server = check_server(port, weights)
    identity = {"weights_sha256": digest(weights), "server": server, "device": device}
    validate_identity(identity)
    header = {"design": design, "identity": identity}
    work.mkdir(parents=True, exist_ok=True)
    marker = work / "identity.json"
    if not marker.exists():
        if any(work.iterdir()):
            raise ValueError("unidentified prior work")
        _write(marker, header)
    if canonical(parse(marker.read_bytes())) != canonical(header):
        raise ValueError("resume requires identical design, backend and weights")
    names = {p.name for p in work.iterdir() if p != marker}
    if names != {f"{i:06}.json" for i in range(len(names))}:
        raise ValueError("resume requires a continuous prefix")
    previous = hash_value(header)

    def take(index, body):
        nonlocal previous
        path = work / f"{index:06}.json"
        if index < len(names):
            row = parse(path.read_bytes())
        else:
            if check_server(port, weights) != server:
                raise ValueError("different model server")
            record = {"request": hash_value(body), "reply": _call(port, body)}
            row = {"record": record, "digest": hash_value([index, previous, record])}
            _write(path, row)
        if (
            not isinstance(row, dict)
            or set(row) != {"record", "digest"}
            or row["digest"] != hash_value([index, previous, row["record"]])
        ):
            raise ValueError("damaged work record")
        previous = row["digest"]
        return row["record"]

    result, _ = assemble(design, identity, take, progress)
    if len(result["records"]) < len(names):
        raise ValueError("trailing records")
    if (
        check_server(port, weights) != server
        or digest(weights) != identity["weights_sha256"]
    ):
        raise ValueError("model changed during run")
    inspect(result)
    out.parent.mkdir(parents=True, exist_ok=True)
    _write(out, result)
    return result


def show(doc):
    print(f"{doc['identity']['device']}, {len(doc['records'])} calls, {doc['usage']}")
    for key, row in doc["summary"]["by_cue"].items():
        print(
            f"{key}: {row['passed']}/{row['episodes']} paths, "
            f"{row['read']} reads, {row['asked']} questions, "
            f"{row['new_damage']} new errors, {row['invalid']} invalid actions"
        )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_subparsers(dest="command", required=True)
    run = action.add_parser("run", help="record a local inference run")
    for p in (action.add_parser("plan", help="show budgets without a model"), run):
        p.add_argument("--panel", choices=PANELS, default="calibration")
        p.add_argument("--reverse", action="store_true")
        p.add_argument("--rotation", type=int, choices=range(3), default=0)
    run.add_argument("--weights", required=True, type=Path)
    run.add_argument("--port", required=True, type=int)
    run.add_argument("--device", required=True, choices=DEVICES)
    run.add_argument("--work", required=True, type=Path)
    run.add_argument("--out", required=True, type=Path)
    replay = action.add_parser("inspect", help="rebuild jobs without a server")
    replay.add_argument("record", type=Path)
    replay.add_argument("--export", type=Path, help="also save a full service report")
    args = parser.parse_args(argv)

    def progress(i, total):
        if i % 20 == 0 or i == total:
            print(f"{i}/{total} histories", file=sys.stderr, flush=True)

    try:
        if args.command == "inspect":
            doc = parse(args.record.read_bytes())
            verified = inspect(doc)
            if args.export:
                save(args.export, verified)
            show(doc)
        else:
            design = plan(args.panel, args.reverse, args.rotation)
            if args.command == "plan":
                print(canonical(design))
            else:
                doc = collect(
                    design,
                    args.weights,
                    args.port,
                    args.device,
                    args.work,
                    args.out,
                    progress=progress,
                )
                show(doc)
    except (
        OSError,
        RuntimeError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        RecursionError,
    ) as exc:
        print(f"service pilot: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
