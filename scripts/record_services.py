"""Collect a registered service or weekly run with an ordered, single-writer reply log."""

from __future__ import annotations

import argparse
import sys
from http.client import HTTPException
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.reply_log import ReplyLog
from upkeepbench.autonomy import pilot as orders
from upkeepbench.autonomy.results import SUBRUNS
from upkeepbench.joint import pilot as weekly
from upkeepbench.lab.catalog import hash_value
from upkeepbench.memory.runner import digest
from upkeepbench.watch.collect import check_server


def collect(*, arm, weights, port, work, device, out, progress=None):
    if out.exists():
        raise FileExistsError(out)
    if out.resolve().is_relative_to(work.resolve()):
        raise ValueError("place the result outside the work directory")
    if arm == "weekly":
        pilot, design = weekly, weekly.plan()
    elif arm in SUBRUNS:
        pilot, design = orders, orders.plan(*SUBRUNS[arm])
    else:
        raise ValueError("unregistered study arm")
    if type(port) is not int or not 1 <= port <= 65535 or device not in pilot.DEVICES:
        raise ValueError("invalid loopback port or device")
    weights = weights.resolve(strict=True)
    server = check_server(port, weights)
    identity = {"server": server, "device": device, "weights_sha256": digest(weights)}
    orders.validate_identity(identity)
    log = ReplyLog(
        work,
        {
            "schema": "upkeepbench.service-prefix/1",
            "arm": arm,
            "design": design,
            "identity": identity,
        },
    )

    def take(index, body):
        if log.index != index:
            raise ValueError("unexpected call position")
        key = hash_value(body)

        def fetch():
            if check_server(port, weights) != server:
                raise ValueError("different model server")
            return pilot._call(port, body)

        return {"request": key, "reply": log.take(key, fetch)}

    doc, _ = pilot.assemble(design, identity, take, progress)
    if (
        check_server(port, weights) != server
        or digest(weights) != identity["weights_sha256"]
    ):
        raise ValueError("model changed during collection")
    pilot.inspect(doc)
    log.verify(
        [{"request": r["request"], "record": r["reply"]} for r in doc["records"]]
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    pilot._write(out, doc)
    return doc


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arm", choices=(*SUBRUNS, "weekly"))
    for name in ("weights", "work", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--device", choices=orders.DEVICES, required=True)
    args = parser.parse_args(argv)

    def progress(i, total):
        if i == total or i % 10 == 0:
            print(f"{i}/{total} histories", file=sys.stderr, flush=True)

    try:
        doc = collect(**vars(args), progress=progress)
        print(f"{len(doc['records'])} replies, digest {doc['digest']}")
    except (
        OSError,
        HTTPException,
        ValueError,
        TypeError,
        RuntimeError,
        KeyError,
        IndexError,
    ) as exc:
        print(f"service collection: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
