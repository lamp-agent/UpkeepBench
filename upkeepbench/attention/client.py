"""Exchange one public Attention observation for one raw UTF-8 action per line.

Fresh layouts hide deterministic branch order. A stateful process still sees
siblings and can remember other boards. Use independent sessions per request
and keep the evaluator, transcripts and salt outside the candidate process.
"""
from __future__ import annotations

from dataclasses import dataclass
from random import Random
from re import fullmatch
from secrets import token_hex

from ..lab.catalog import hash_value
from ..lab.guest import canonical
from . import protocol
from .panel import Board, WORLDS, boards

LIMIT = 65536
TRANSPORT = "attention-jsonl-v1"
FRESH_TRANSPORT = "attention-jsonl-fresh-v2"


@dataclass(frozen=True)
class _Traversal(Board):
    """Change only the visit order of the frozen policy tree."""

    order: dict[tuple[int, int], tuple[int, int]]

    def resolve(self, bits):
        return super().resolve(self.order[bits])


def _fresh(ask, salt):
    ordered = list(boards())
    Random(salt + "/board-order").shuffle(ordered)
    paths = {}
    for board in ordered:
        # Separate this permutation from queue labels and board order. Even
        # paired budgets for the same queues have independent branch orders.
        worlds = sorted(WORLDS, key=lambda bits: hash_value(["world-order", salt, board.id, bits]))
        order = dict(zip(WORLDS, worlds, strict=True))
        shuffled = _Traversal(board.id, board.budget, board.queues, order)
        rows, visited = protocol.play(shuffled, ask, salt=salt)

        # Replay in canonical world coordinates without any extra model calls.
        records = {row["request"]: row["record"] for row in rows}

        def replay(_tag, packet):
            record = records.pop(hash_value(packet), None)
            if record is None:
                raise ValueError("missing or duplicate public observation")
            return record

        _, canonical_paths = protocol.play(board, replay, salt=salt)
        expected = {(key, order[bits]): trace for (key, bits), trace in visited.items()}
        if records or canonical_paths != expected:
            raise ValueError("branch replay differs from canonical coordinates")
        paths.update(canonical_paths)
    return paths


def _collect(respond, salt):
    rows = []

    def ask(_tag, packet):
        # Only public observations cross the wire. The evaluator owns the
        # traversal and shares one answer across indistinguishable worlds.
        digest = hash_value(packet)
        text = respond(packet, digest)
        if (not isinstance(text, str) or "\n" in text or "\r" in text
                or len(text.encode("utf8")) + 1 > LIMIT):
            raise ValueError("invalid or oversized response line")
        rows.append(dict(request=digest, content=text))
        # Local record validation requires integer counters. Do not report
        # these placeholders as actual token counts or inference timings.
        return dict(content=text, finish="stop", usage=dict(prompt_tokens=0, completion_tokens=0, elapsed_ms=0))

    if salt is None:
        _, paths = protocol.run(ask)
    else:
        paths = _fresh(ask, salt)
    archive = dict(transport=TRANSPORT, panel=hash_value(protocol.manifest()), telemetry=None, rows=rows)
    if salt is not None:
        archive.update(transport=FRESH_TRANSPORT, salt=salt)
    return archive, paths


def interact(reader, writer, *, fresh=False):
    """Flush each observation before consuming a bounded LF or CRLF response."""
    def respond(packet, _digest):
        writer.write(canonical(packet).encode("ascii") + b"\n")
        writer.flush()
        line = reader.readline(LIMIT + 1)
        if len(line) > LIMIT or not line.endswith(b"\n"):
            raise ValueError("incomplete line or oversized answer")
        return line[:-1].removesuffix(b"\r").decode("utf8")

    return _collect(respond, token_hex(32) if fresh else None)[0]


def verify(archive):
    """Regenerate every observation and reconstruct the resulting booking paths."""
    if not isinstance(archive, dict) or not isinstance(archive.get("rows"), list):
        raise ValueError("expected an external archive with rows")
    salt = None
    if archive.get("transport") == FRESH_TRANSPORT:
        salt = archive.get("salt")
        if not isinstance(salt, str) or not fullmatch("[0-9a-f]{64}", salt):
            raise ValueError("invalid layout salt")
    elif archive.get("transport") != TRANSPORT or "salt" in archive:
        raise ValueError("unexpected external transport")
    rows = iter(archive["rows"])

    def respond(_packet, digest):
        row = next(rows, None)
        if not isinstance(row, dict) or row.get("request") != digest:
            raise ValueError("response order or request mismatch")
        return row.get("content")

    expected, paths = _collect(respond, salt)
    if canonical(archive) != canonical(expected):
        raise ValueError("inconsistent external archive")
    return paths
