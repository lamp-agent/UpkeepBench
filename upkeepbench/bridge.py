"""Collect Watch decisions from a trusted parent process over UTF-8 JSON lines.

Each flushed request is the public inference body. Reply with one record containing
the raw content, finish reason and self-reported usage, including prompt_tokens,
completion_tokens and elapsed_ms. The parent supplies the model. Watch runs the
installed skill only in its pinned offline Docker environment.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import BinaryIO

from .lab.catalog import hash_value
from .lab.guest import canonical, parse
from .upgrade.collect import save
from .watch.catalog import cases
from .watch.collect import validate
from .watch.protocol import manifest, trajectory
from .watch.runtime import Runtime

MAX_LINE = 65536  # Bytes including the LF or CRLF terminator.


def _reply(reader: BinaryIO) -> dict:
    line = reader.readline(MAX_LINE + 1)
    if not line:
        raise ValueError("unexpected EOF while waiting for a record")
    if len(line) > MAX_LINE:
        raise ValueError(f"record exceeds {MAX_LINE} bytes")
    if not line.endswith(b"\n"):
        raise ValueError("unterminated record")
    if not line.strip():
        raise ValueError("empty record")
    try:
        record = parse(line.decode("utf-8"))
        canonical(record)  # Reject nonfinite numbers including exponent overflow.
    except (ValueError, RecursionError):
        raise ValueError("expected one UTF-8 JSON record with unique keys") from None
    validate(record)
    return record  # Watch evaluates invalid model content without a retry.


def run(reader: BinaryIO, writer: BinaryIO, runtime, label: str) -> dict:
    """Exchange one request and reply per decision and return a scoreable archive."""
    if not isinstance(label, str) or not label.strip():
        raise ValueError("a nonempty label is required")

    def actor(_key, payload):
        writer.write(canonical(payload).encode("utf-8") + b"\n")
        writer.flush()
        return _reply(reader)

    logs = {}
    for _, scenario in cases():
        _, logs[scenario.name], _ = trajectory(scenario, actor, runtime)
    identity = dict(panel=hash_value(manifest()), transport="stdio-jsonl-v1",
                    label=label, self_reported=["label", "usage"])
    return dict(identity=identity, logs=logs)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new Watch answers archive")
    parser.add_argument("--label", required=True, help="self-reported candidate label")
    parser.add_argument("--cache", type=Path, default=Path("runs/wheels"))
    args = parser.parse_args(argv)
    try:
        if args.out.exists() or args.out.is_symlink():
            raise FileExistsError("output already exists")
        archive = run(sys.stdin.buffer, sys.stdout.buffer, Runtime(args.cache), args.label)
        save(args.out, archive)  # Exclusive creation only after every decision is recorded.
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"bridge: {exc}", file=sys.stderr)
        return 1
    print("Watch answers saved.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
