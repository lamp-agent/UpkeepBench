"""Match the frozen clarification cases to a second set of authored messages.

These checks establish the same speaker, option, annotated role and decision
problem. Whether the wording conveys the same intent requires human judgment.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from ...lab.catalog import hash_value
from ...lab.guest import canonical, parse
from .. import storage
from ..clarify import bounds, engine, protocol, study

RETELL = Path(__file__).with_name("retell.json")
POLICIES = ("offset", "wait_first", "annotated")


def _keys(data, expected):
    if not isinstance(data, dict) or set(data) != set(expected):
        raise ValueError("unexpected retelling fields, people or services")


def _messages(member):
    return [*member["updates"], member["exception"]]


def _value(text, options):
    if not isinstance(text, str) or len(text.splitlines()) != 1 or text != text.strip():
        raise ValueError("expected a single message")
    hits = [option for option in options if option in text]
    if len(hits) != 1:
        raise ValueError("expected one named option")
    return hits[0]


def cases():
    """Replace only the three standing instructions and single exception per person."""
    rows = protocol.cases()
    edits = parse(RETELL.read_bytes())
    _keys(edits, (c["id"] for c in rows))
    for case in rows:
        people = edits[case["id"]]
        _keys(people, (m["name"] for m in case["members"]))
        options = [v for m in case["members"] for v in m["options"]]
        for member in case["members"]:
            edit = people[member["name"]]
            _keys(edit, ("updates", "exception"))
            if not isinstance(edit["updates"], list) or len(edit["updates"]) != 3:
                raise ValueError("expected three retold instructions")
            original, retold = _messages(member), _messages(edit)
            for old, new in zip(original, retold, strict=True):
                if _value(old, options) != _value(new, options):
                    raise ValueError("retelling changed the named value")
            if len(set(original + retold)) != 8:
                raise ValueError("duplicate or unchanged message")
            member.update(edit)
    return rows


def _lines(rows):
    for case in rows:
        for member in case["members"]:
            for text in _messages(member):
                yield member["name"] + ": " + text


def _check_files(left, right, replacements):
    # Keep the original JSONL bytes, including whitespace, timestamps and cursors.
    expected = storage.disk(storage.verify(left))
    actual = storage.disk(storage.verify(right))
    for old, new in zip(left["pending"], right["pending"], strict=True):
        if replacements.get(old) != new:
            raise ValueError("message sender, order or wording changed")
        expected[storage.HISTORY] = expected[storage.HISTORY].replace(
            json.dumps(old, ensure_ascii=False), json.dumps(new, ensure_ascii=False), 1
        )
    if actual != expected:
        raise ValueError("file changed outside message text")


def _public(start):
    packet = protocol.packet(start.case, start.view, True, start.replay)
    if hash_value(protocol.wire(packet)) != start.public:
        raise ValueError("incorrect public digest")
    del packet["history"]
    return canonical(
        [
            start.tag,
            start.case["id"],
            start.side,
            start.mask,
            start.targets,
            start.replay,
            packet,
        ]
    )


def _groups(panel, definitions):
    starts, groups, limits = panel
    if len(starts) != 432 or len({s.tag for s in starts}) != 432:
        raise ValueError("expected 432 distinct situations")
    members = defaultdict(list)
    for s in starts:
        if s.case not in definitions:
            raise ValueError("unknown service or changed reply wording")
        members[s.public].append(s.targets)
    if members != groups or limits.keys() != groups.keys():
        raise ValueError("incorrect public groups")
    return starts


def prepare(store):
    """Use one store. Require a bijection of observations and equal feasible plans."""
    original, retold = protocol.cases(), cases()
    replacements = dict(zip(_lines(original), _lines(retold), strict=True))
    left = engine.prepare(store, original)
    right = engine.prepare(store, retold)
    forward, inverse = {}, {}
    for a, b in zip(_groups(left, original), _groups(right, retold), strict=True):
        if _public(a) != _public(b):
            raise ValueError("different situation or non-history input")
        _check_files(a.view, b.view, replacements)
        x, y = a.public, b.public
        if forward.setdefault(x, y) != y or inverse.setdefault(y, x) != x:
            raise ValueError("a public group split or merged")
        if left[1][x] != right[1][y]:
            raise ValueError("different compatible pairs")
        expected = canonical(bounds.solve(left[1][x], replay=a.replay))
        if canonical(left[2][x]) != expected or canonical(right[2][y]) != expected:
            raise ValueError("different decision bounds")
    return {"original": left, "retold": right}


def actor(name):
    """Use the frozen planner with a position rule, its own parser or author annotations.

    The annotated control knows which published sentences are standing
    instructions. It sees no hidden world and extracts values only from the
    current observation. This is a calibration control for these exact texts.
    """
    if name not in POLICIES:
        raise ValueError("unknown wording control")
    planner = study.scripted("wait_first")
    if name == "wait_first":
        return planner
    annotations = {}
    if name == "annotated":
        for case in protocol.cases() + cases():
            for member in case["members"]:
                for text in _messages(member):
                    annotations[member["name"] + ": " + text] = (
                        text != member["exception"]
                    )

    def decide(_tag, _turn, body):
        options = {m["name"]: m["options"] for m in body["members"]}
        known = []
        for line in body["history"]:
            author, _, text = line.partition(": ")
            if name == "offset":
                standing = 0 <= text.find("default") < 40
            else:
                standing = annotations.get(line, False)
            if standing:
                known.append(author + ": " + _value(text, options[author]))
        return planner(None, None, {**body, "history": known})

    return decide
