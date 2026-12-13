"""One public Dispatch request and one raw action per JSON Lines exchange."""
from __future__ import annotations

from ..lab.catalog import hash_value
from ..lab.guest import canonical
from . import study
from .protocol import manifest

LIMIT = 65536
TRANSPORT = "dispatch-jsonl-v1"


def _collect(respond, ledger):
    def call(_tag, body):
        text = respond(body)
        if (not isinstance(text, str) or "\n" in text or "\r" in text
                or len(text.encode("utf8")) + 1 > LIMIT):
            raise ValueError("invalid or oversized response line")
        # The local collector requires integer usage fields. Discard these placeholders
        # before exporting anything. Only Session.step interprets the raw action.
        return dict(content=text, finish="stop", usage=dict(prompt_tokens=0, completion_tokens=0, elapsed_ms=0))

    log, sessions = study.collection(label="external", call=call, ledger=ledger)
    rows = [dict(request=r["request"], content=r["record"]["content"]) for r in log]
    return dict(transport=TRANSPORT, panel=hash_value(manifest()), telemetry=None, rows=rows), sessions


def interact(reader, writer, ledger):
    """Flush each distinct observation before reading a bounded UTF-8 response."""
    def respond(body):
        writer.write(canonical(body).encode("ascii") + b"\n")
        writer.flush()
        line = reader.readline(LIMIT + 1)
        if len(line) > LIMIT or not line.endswith(b"\n"):
            raise ValueError("incomplete line or oversized answer")
        return line[:-1].removesuffix(b"\r").decode("utf8")

    return _collect(respond, ledger)[0]


def verify(archive, ledger):
    """Replay the exact observation sequence and return first and return sessions."""
    if not isinstance(archive, dict) or not isinstance(archive.get("rows"), list):
        raise ValueError("expected an external archive with rows")
    rows = iter(archive["rows"])

    def respond(body):
        row = next(rows, None)
        if not isinstance(row, dict) or row.get("request") != hash_value(body):
            raise ValueError("response order or request mismatch")
        return row.get("content")

    expected, sessions = _collect(respond, ledger)
    if canonical(archive) != canonical(expected):
        raise ValueError("inconsistent external archive")
    return sessions
