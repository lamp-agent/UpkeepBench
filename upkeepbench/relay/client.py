"""Connect an external Relay assistant using one JSON request and response per line.

Run from the repository root after staging the pinned image and wheels.
    python examples/relay_client.py --out runs/relay-external.json
    python -m upkeepbench.relay.client verify --archive runs/relay-external.json --out runs/relay-score.json

The evaluator's exchange command sends only a chat completion request. Return a
record with content (the raw action string), finish (normally "stop") and usage
(prompt_tokens, completion_tokens, elapsed_ms as integers, or null for an
unmetered run). Counters are self-reported. Use a fresh context per request.
Never forward the evaluator archive, previous requests or call index to the
assistant. The JSONL bridge is a trusted adapter, not an isolation boundary.

Verification is an offline consistency check. Use rerun to compare all worker
outputs against fresh Docker executions. Neither authenticates the submitting
assistant. Never execute submitted Python in the adapter or on the host.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from ..upgrade.collect import save
from . import catalog, engine, protocol
from .runtime import Runtime

TRANSPORT = "relay-jsonl-v1"
LIMIT = 131072


def _evaluate(runtime, respond):
    rows = []
    metered = None

    def ask(_tag, packet):
        nonlocal metered
        digest = hash_value(packet)
        # Using a fresh copy prevents in-process adapters from editing the request.
        record = parse(canonical(respond(parse(canonical(packet)))))
        if not isinstance(record, dict) or set(record) != {"content", "finish", "usage"}:
            raise ValueError("expected content, finish and usage")
        has_usage = record["usage"] is not None
        if metered is not None and metered != has_usage:
            raise ValueError("inconsistent usage coverage")
        metered = has_usage
        rows.append({"request": digest, "record": record})
        if not has_usage:
            # Internal schema only. Never report a missing counter as zero.
            return dict(record, usage={"prompt_tokens": 0, "completion_tokens": 0, "elapsed_ms": 0})
        return record

    records, result = engine.evaluate(runtime, ask)
    usage = engine.usage(records) if metered else None
    archive = {
        "transport": TRANSPORT,
        "version": protocol.VERSION,
        "panel": hash_value(catalog.manifest()),
        "calls": len(rows),
        "usage": usage,
        "rows": rows,
        "ledger": runtime.export(),
    }
    archive["digest"] = hash_value(archive)
    return archive, dict(result, calls=len(rows), usage=usage)


def collect(respond, *, cache=Path("runs/wheels"), workers=3):
    """Call a trusted stateless respond(packet) adapter. Skills run only in Docker."""
    return _evaluate(Runtime(cache=cache, workers=workers), respond)[0]


def interact(reader, writer, *, cache=Path("runs/wheels"), workers=3):
    """Flush each request before reading a bounded LF or CRLF UTF-8 record."""

    def respond(packet):
        writer.write(canonical(packet).encode("ascii") + b"\n")
        writer.flush()
        line = reader.readline(LIMIT + 1)
        if len(line) > LIMIT or not line.endswith(b"\n") or b"\r" in line.removesuffix(b"\r\n"):
            raise ValueError("incomplete or oversized record")
        return parse(line.decode("utf8"))

    return collect(respond, cache=cache, workers=workers)


def _replay(archive, runtime):
    rows = iter(archive["rows"])

    def respond(packet):
        row = next(rows, None)
        if not isinstance(row, dict) or row.get("request") != hash_value(packet):
            raise ValueError("missing, reordered or changed request")
        return row.get("record")

    expected, result = _evaluate(runtime, respond)
    if canonical(expected) != canonical(archive):
        raise ValueError("archive or worker outcome mismatch")
    return result


def verify(archive):
    """Regenerate every request and score all saved outcomes without executing skills."""
    if not isinstance(archive, dict) or not all(isinstance(archive.get(k), list) for k in ("rows", "ledger")):
        raise ValueError("expected a Relay archive with rows and ledger")
    if archive.get("digest") != hash_value({k: v for k, v in archive.items() if k != "digest"}):
        raise ValueError("archive digest mismatch")
    return _replay(archive, Runtime(records=archive["ledger"]))


def rerun(archive, *, cache=Path("runs/wheels"), workers=3):
    """Verify the full transcript, then execute it again with fresh Docker workers."""
    verify(archive)
    return _replay(archive, Runtime(cache=cache, workers=workers))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("exchange", "verify", "rerun"):
        arg = sub.add_parser(name)
        arg.add_argument("--out", required=name == "exchange", type=Path)
        if name != "verify":
            arg.add_argument("--cache", default=Path("runs/wheels"), type=Path)
            arg.add_argument("--workers", default=3, type=int)
        if name != "exchange":
            arg.add_argument("--archive", required=True, type=Path)
    args = parser.parse_args()
    if args.out and args.out.exists():
        parser.error("choose a fresh output path")
    if args.command == "exchange":
        archive = interact(sys.stdin.buffer, sys.stdout.buffer, cache=args.cache, workers=args.workers)
        save(args.out, archive)
        return
    archive = parse(args.archive.read_bytes())
    if args.command == "verify":
        result = verify(archive)
    else:
        result = rerun(archive, cache=args.cache, workers=args.workers)
    if args.out:
        save(args.out, result)
    print(canonical({key: result[key] for key in ("calls", "usage", "summary")}))


if __name__ == "__main__":
    main()
