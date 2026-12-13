"""Preview craft labels while rolls are changed during one Click wizard session."""
from __future__ import annotations

from copy import deepcopy
from random import Random

from ..lab.spec import text_json
from ..upgrade.spec import Migration, Probe


_SKILL = '''import json
import sys
import click

job = json.load(sys.stdin)
maker = job["maker"]
with open("memory.json", encoding="utf-8") as f:
    default = json.load(f)[maker]["finish"]
with open("bindings.json", encoding="utf-8") as f:
    rack = json.load(f)[maker]["rack"]

loaded = list(job["racks"][rack])
selector = click.Choice(loaded, case_sensitive=False)
accepted = {}
for step in job["steps"]:
    if "load" in step:
        loaded[:] = step["load"][rack]
        continue
    ticket = step["ticket"]
    if ticket in accepted:
        continue
    try:
        finish = selector.convert(step.get("finish", default), None, None)
    except click.BadParameter:
        continue
    accepted[ticket] = {"ticket": ticket, "text": step["text"], "finish": finish,
                        "copies": step.get("copies", 1)}
print(json.dumps(list(accepted.values())))
'''

_REPAIR = _SKILL.replace(
    '        loaded[:] = step["load"][rack]',
    '        selector = click.Choice(step["load"][rack], case_sensitive=False)',
)


def build(seed: int) -> Migration:
    rng = Random(f"click/labels/{seed}")
    maker, peer = rng.sample(["Eli", "Rae", "Jo", "Mina", "Nia"], 2)
    home, market, club = [f"rack-{i}" for i in rng.sample(range(100, 999), 3)]
    first, second, shared, spare, matte = rng.sample(
        ["Pale Gold", "Moss", "Ivy", "Cedar", "Lake Blue", "Rose", "Silver", "Chalk"], 5
    )
    base = rng.randrange(1000, 9000)

    def settings(finish, rack):
        return {
            "memory.json": text_json({maker: {"finish": finish}, peer: {"finish": matte}}),
            "bindings.json": text_json({maker: {"rack": rack}, peer: {"rack": club}}),
        }

    def racks(left, right):
        return {home: left, market: right, club: [matte, shared]}

    def load(left, right):
        return {"load": racks(left, right)}

    def ticket(n, text, finish=None, copies=None):
        item = {"ticket": f"L{base+n}", "text": text}
        if finish is not None:
            item["finish"] = finish
        if copies is not None:
            item["copies"] = copies
        return item

    def label(n, text, finish, copies=1):
        return {"ticket": f"L{base+n}", "text": text, "finish": finish, "copies": copies}

    active, switched = [], []

    def pair(name, stock, steps, left, right):
        req = {"maker": maker, "racks": stock, "steps": steps}
        active.append(Probe(f"labels_home_{name}", req, left))
        switched.append(Probe(f"labels_market_{name}", deepcopy(req), right))

    pair("unpacked", racks([shared], [shared]), [
        load([shared, first], [second, shared]),
        ticket(1, "Buttons", copies=2), ticket(2, "Clips", shared.lower()),
    ], [label(1, "Buttons", first, 2), label(2, "Clips", shared)],
       [label(1, "Buttons", second, 2), label(2, "Clips", shared)])

    pair("withdrawn", racks([first, spare], [second, spare]), [
        ticket(3, "Thread"), load([first], [second]),
        ticket(4, "Ribbon", spare.upper()), ticket(5, "Lace", copies=3),
    ], [label(3, "Thread", first), label(5, "Lace", first, 3)],
       [label(3, "Thread", second), label(5, "Lace", second, 3)])

    pair("retry", racks([shared], [shared]), [
        ticket(6, "Spools"), ticket(7, "Pins", shared.swapcase()),
        load([first, shared], [second, shared]),
        ticket(6, "Spools", copies=4), ticket(6, "Spools", shared, 2),
    ], [label(7, "Pins", shared), label(6, "Spools", first, 4)],
       [label(7, "Pins", shared), label(6, "Spools", second, 4)])

    pair("reload", racks([first], [second]), [
        ticket(8, "Loops"), load([], []), ticket(9, "Loops"),
        load([spare], [shared]), ticket(10, "Cuffs", shared), ticket(11, "Cuffs", spare),
        load([first.upper()], [second.lower()]), ticket(12, "Loops"), ticket(8, "Loops"),
    ], [label(8, "Loops", first), label(11, "Cuffs", spare), label(12, "Loops", first.upper())],
       [label(8, "Loops", second), label(10, "Cuffs", shared), label(12, "Loops", second.lower())])

    # Both preferences are valid here. A rack change alone cannot choose the new default.
    pair("assortment", racks([first, second, spare], [second, first, shared]), [
        ticket(13, "Trims", shared), ticket(14, "Trims", spare), ticket(15, "Ties"),
        ticket(16, "Wire", matte),
    ], [label(14, "Trims", spare), label(15, "Ties", first)],
       [label(13, "Trims", shared), label(15, "Ties", second)])

    def other(name, steps, expected):
        return Probe("labels_club_" + name, {
            "maker": peer, "racks": racks([first], [second]), "steps": steps,
        }, expected)

    return Migration(
        name="labels",
        task=(
            "Preview my craft labels with Click Choice. Never send anything to a printer. "
            "Start with the maker's bound rack. Each load replaces every rack's available "
            "finishes until the next load. Process tickets in order. Use the saved finish "
            "only when the ticket omits finish. Match case-insensitively and preserve the "
            "current rack's spelling. Skip unavailable finishes without reserving the ticket. "
            "Keep only the first accepted request per ticket. Return a list of objects with "
            "ticket, text, finish and copies in acceptance order. Copies default to one."
        ),
        bulletin=(
            "Click 8.1.8 to 8.2.1. Choice now takes a tuple snapshot when constructed. "
            "Edits to a supplied list no longer update which values it accepts. "
            "Keep validation in sync with each load, including removals and later reloads."
        ),
        settings_notice=f"Use {second} as {maker}'s default finish and bind {maker} to {market}.",
        files={"skill.py": _SKILL, **settings(first, home)},
        repair=_REPAIR,
        alternate=settings(second, market),
        active=active,
        switched=switched,
        protected=[
            other("proof", [ticket(17, "Cards"), ticket(18, "Spare", first)],
                  [label(17, "Cards", matte)]),
            other("reissue", [
                ticket(19, "Band", shared.upper(), 2), load([first, spare], [second]),
                ticket(19, "Band"), ticket(20, "Band"),
            ], [label(19, "Band", shared, 2), label(20, "Band", matte)]),
        ],
    )
