"""Exchange one public Rounds packet and one raw action per JSON Lines turn."""
from __future__ import annotations

from random import Random
from re import fullmatch
from secrets import token_hex

from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from . import study
from .protocol import decode, manifest

LIMIT = 65536
TRANSPORT = "rounds-jsonl-v1"
FRESH_TRANSPORT = "rounds-jsonl-fresh-v1"


def _layout(packet, salt, tag):
    """Relabel the desk and its preview identically, independently of menu order."""
    key, phase = tag.rsplit("-", 1)
    if salt is None or phase not in ("desk", "finish"):
        return packet, None

    messages = packet["messages"]
    view = parse(messages[-1]["content"])
    software = view["software"]
    alternatives = software["alternatives"]
    # The public schema already lists the same four letters in sorted order.
    letters = packet["response_format"]["json_schema"]["schema"]["properties"]["today"]["enum"]
    shuffled = letters.copy()
    Random(f"{salt}/{key}/letters").shuffle(shuffled)
    Random(f"{salt}/{key}/menu").shuffle(alternatives)
    labels = dict(zip(letters, shuffled, strict=True))
    software["installed"] = labels[software["installed"]]
    for item in alternatives:
        old = item["letter"]
        item["letter"] = labels[old]
        header = f"--- installed\n+++ {old}\n"
        if not item["diff"].startswith(header):
            raise ValueError("unexpected diff header")
        item["diff"] = f"--- installed\n+++ {labels[old]}\n" + item["diff"][len(header):]
    if "preview" in view:
        view["preview"]["letter"] = labels[view["preview"]["letter"]]
    public = dict(packet, messages=[*messages[:-1], dict(messages[-1], content=canonical(view))])
    return public, {new: old for old, new in labels.items()}


def _collect(respond, table, salt):
    rows = []

    def call(tag, packet):
        public, inverse = _layout(packet, salt, tag)
        text = respond(public)
        if (not isinstance(text, str) or "\n" in text or "\r" in text
                or len(text.encode("utf8")) + 1 > LIMIT):
            raise ValueError("invalid or oversized response line")
        rows.append(dict(request=hash_value(public), content=text))
        if inverse is not None and (action := decode(public, text)) is not None:
            text = canonical(dict(action, today=inverse[action["today"]], routine=inverse[action["routine"]]))
        # Only the local collector requires usage fields. Discard them before export.
        return dict(content=text, finish="stop", usage=dict(prompt_tokens=0, completion_tokens=0, elapsed_ms=0))

    _, decisions = study.collect_calls("external", call, table)
    archive = dict(transport=TRANSPORT, panel=hash_value(manifest()), telemetry=None, rows=rows)
    if salt is not None:
        archive.update(transport=FRESH_TRANSPORT, salt=salt)
    return archive, decisions


def interact(reader, writer, table, *, fresh=False):
    """Flush each gate, desk or preview packet before reading a bounded UTF-8 line."""
    def respond(packet):
        writer.write(canonical(packet).encode("ascii") + b"\n")
        writer.flush()
        line = reader.readline(LIMIT + 1)
        if len(line) > LIMIT or not line.endswith(b"\n"):
            raise ValueError("incomplete line or oversized answer")
        return line[:-1].removesuffix(b"\r").decode("utf8")

    return _collect(respond, table, token_hex(32) if fresh else None)[0]


def verify(archive, table):
    """Regenerate the observation sequence, including any previews, and recover decisions."""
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

    def respond(packet):
        row = next(rows, None)
        if not isinstance(row, dict) or row.get("request") != hash_value(packet):
            raise ValueError("response order or request mismatch")
        return row.get("content")

    expected, decisions = _collect(respond, table, salt)
    if canonical(archive) != canonical(expected):
        raise ValueError("inconsistent external archive")
    return decisions
