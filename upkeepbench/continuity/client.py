"""A two-pass JSON Lines interface for clients that run outside the evaluator."""
from __future__ import annotations

from ..lab.catalog import hash_value
from ..lab.guest import canonical
from .collect import collection
from .protocol import manifest

LIMIT = 65536
LABEL = "external"
TRANSPORT = "continuity-jsonl-v1"


def interact(reader, writer):
    """Send one public request, then expect one line containing the actual action."""
    def call(tag, payload):
        writer.write(canonical(payload).encode("ascii") + b"\n")
        writer.flush()
        line = reader.readline(LIMIT + 1)
        if not line or len(line) > LIMIT or not line.endswith(b"\n"):
            raise ValueError("incomplete line or oversized answer")
        return line[:-1].removesuffix(b"\r").decode("utf8")

    return external(call)


def external(respond):
    rows = []

    def call(tag, payload):
        digest = hash_value(payload)
        text = respond(tag, payload)
        if (not isinstance(text, str) or "\n" in text or "\r" in text
                or len(text.encode("utf8")) + 1 > LIMIT):
            raise ValueError("invalid or oversized response line")
        rows.append(dict(tag=tag, request=digest, content=text))
        # Internal transport adapter only. No inference costs are inferred or exported.
        return dict(content=text, finish="stop", usage=dict(prompt_tokens=0, completion_tokens=0, elapsed_ms=0))

    collection(LABEL, call)
    return dict(transport=TRANSPORT, panel=hash_value(manifest()), telemetry=None, rows=rows)


def verify(archive):
    rows = iter(archive["rows"])

    def call(tag, payload):
        row = next(rows, None)
        if not row or row["tag"] != tag or row["request"] != hash_value(payload):
            raise ValueError("response order or request mismatch")
        return row["content"]

    if canonical(external(call)) != canonical(archive):
        raise ValueError("inconsistent external archive")
    return {r["tag"]: dict(content=r["content"], finish="stop") for r in archive["rows"]}
