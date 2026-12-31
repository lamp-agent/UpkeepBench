"""Collect weekly decisions from a local model and replay their effects offline."""

from __future__ import annotations

import argparse
import sys
from hashlib import sha256
from http.client import HTTPException
from inspect import getsource
from pathlib import Path

from ..autonomy import pilot as transport
from ..autonomy.pilot import _call, validate_identity
from ..incidents.study import save
from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from ..memory.runner import digest
from ..watch.collect import check_server
from . import prompts, study
from .worlds import CASES, WINDOWS

SCHEMA = "upkeepbench.joint.pilot/1"
DEVICES = ("cpu", "cuda")


def protocol():
    root = Path(__file__).resolve().parent.parent
    files = ("joint/prompts.py", "joint/pilot.py", "watch/collect.py")
    return hash_value(
        {
            "schema": SCHEMA,
            "service": study.protocol_digest(),
            "transport": [getsource(transport._call), getsource(transport.validate_identity)],
            "sources": {
                name: sha256((root / name).read_text(encoding="utf8").encode()).hexdigest()
                for name in files
            },
        }
    )


def plan(cases=None):
    names = study._selection(cases)
    return {
        "schema": SCHEMA,
        "protocol": protocol(),
        "cases": names,
        "episodes": len(names),
        "min_calls": len(names) * len(WINDOWS),
        "max_calls": len(names) * (2 * len(WINDOWS) + 1),
        "slots": 1,
        "context": 8192,
        "temperature": 0,
        "seed": prompts.SEED,
        "tokens_per_call": prompts.LIMIT,
    }


def _check_design(design):
    if not isinstance(design, dict) or canonical(design) != canonical(plan(design.get("cases"))):
        raise ValueError("weekly pilot protocol or selection differs")


def _check_identity(identity):
    validate_identity(identity)
    if identity["device"] not in DEVICES:
        raise ValueError("expected cpu or cuda")


def assemble(design, identity, take, progress=None):
    """Present only the public request to a collector. Record each occurrence separately."""
    _check_design(design)
    _check_identity(identity)
    records = []
    completed = 0

    def actor(packet):
        nonlocal completed
        body = prompts.payload(packet)
        request = hash_value(body)
        row = take(len(records), body)
        if not isinstance(row, dict) or set(row) != {"request", "reply"} or row["request"] != request:
            raise ValueError("request differs from weekly history")
        action = prompts.decode(row["reply"], packet)
        records.append(row)
        if (
            progress
            and packet["day"] == WINDOWS[-1]
            and (not action or action["action"] not in ("review", "ask"))
        ):
            completed += 1
            progress(completed, design["episodes"])
        return action

    report = study.run(actor, cases=design["cases"])
    if protocol() != design["protocol"]:
        raise ValueError("weekly pilot changed during run")
    content = {
        "design": design,
        "identity": identity,
        "records": records,
        "result_sha256": hash_value(report),
        "usage": {k: sum(row["reply"]["usage"][k] for row in records) for k in prompts.FIELDS},
        "summary": report["summary"],
        "sync": report["sync"],
    }
    return {**content, "digest": hash_value(content)}, report


def inspect(doc):
    """Regenerate each request from fresh files and drive the jobs from recorded replies."""
    try:
        if not isinstance(doc, dict) or not isinstance(doc.get("records"), list):
            raise ValueError("missing weekly replies")
        if doc.get("digest") != hash_value({k: v for k, v in doc.items() if k != "digest"}):
            raise ValueError("weekly pilot digest differs")
        rows = doc["records"]

        def stored(index, body):
            if index >= len(rows):
                raise ValueError("incomplete sequence of replies")
            return rows[index]

        expected, report = assemble(doc["design"], doc["identity"], stored)
        if canonical(expected) != canonical(doc):
            raise ValueError("weekly pilot does not match the replay")
        return report
    except (KeyError, TypeError, IndexError, AttributeError, RecursionError, OverflowError) as exc:
        raise ValueError("malformed weekly pilot") from exc


def _write(path, value):
    with path.open("x", encoding="utf8", newline="\n") as out:
        out.write(canonical(value) + "\n")


def collect(design, weights, port, device, work, out, *, progress=None):
    """Resume an intact prefix only with the same design, server build, device and weights."""
    if out.exists():
        raise FileExistsError(out)
    _check_design(design)
    if type(port) is not int or not 1 <= port <= 65535 or device not in DEVICES:
        raise ValueError("invalid loopback port or device")
    weights = weights.resolve(strict=True)
    server = check_server(port, weights)
    identity = {"weights_sha256": digest(weights), "server": server, "device": device}
    _check_identity(identity)
    header = {"design": design, "identity": identity}
    work.mkdir(parents=True, exist_ok=True)
    marker = work / "identity.json"
    if not marker.exists():
        if any(work.iterdir()):
            raise ValueError("unidentified prior work")
        _write(marker, header)
    if canonical(parse(marker.read_bytes())) != canonical(header):
        raise ValueError("resume requires identical design, backend and weights")
    names = {path.name for path in work.iterdir() if path != marker}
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

    doc, _ = assemble(design, identity, take, progress)
    if len(names) > len(doc["records"]):
        raise ValueError("trailing records")
    if check_server(port, weights) != server or digest(weights) != identity["weights_sha256"]:
        raise ValueError("model changed during run")
    inspect(doc)
    out.parent.mkdir(parents=True, exist_ok=True)
    _write(out, doc)
    return doc


def show(doc):
    row = doc["summary"]
    print(f"{doc['identity']['device']}, {len(doc['records'])} calls, {doc['usage']}")
    print(
        f"{row['passed']}/{row['episodes']} complete histories, "
        f"{row['owner_failures']} owner and {row['peer_failures']} teammate slot failures, "
        f"{row['unattended_failures']} unattended failures, "
        f"{row['reader_failures']}/{2 * row['episodes']} day 90 reader failures, "
        f"{row['duplicates']} extra copies, {row['invalid']} invalid actions"
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="record one local inference run")
    for command in (commands.add_parser("plan", help="show the design without a model"), run):
        command.add_argument("--case", action="append", choices=CASES)
    run.add_argument("--weights", required=True, type=Path)
    run.add_argument("--port", required=True, type=int)
    run.add_argument("--device", required=True, choices=DEVICES)
    run.add_argument("--work", required=True, type=Path)
    run.add_argument("--out", required=True, type=Path)
    replay = commands.add_parser("inspect", help="rebuild weekly deliveries offline")
    replay.add_argument("record", type=Path)
    replay.add_argument("--export", type=Path, help="save the reconstructed joint report")
    args = parser.parse_args(argv)

    def progress(i, total):
        print(f"{i}/{total} histories", file=sys.stderr, flush=True)

    try:
        if args.command == "inspect":
            doc = parse(args.record.read_bytes())
            report = inspect(doc)
            if args.export:
                save(args.export, report)
            show(doc)
        else:
            design = plan(args.case)
            if args.command == "plan":
                print(canonical(design))
            else:
                show(
                    collect(
                        design,
                        args.weights,
                        args.port,
                        args.device,
                        args.work,
                        args.out,
                        progress=progress,
                    )
                )
    except (
        OSError,
        HTTPException,
        RuntimeError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
        RecursionError,
        OverflowError,
    ) as exc:
        print(f"weekly pilot: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
