"""One thirteen-week field reporting service. The evaluator keeps the history keys private."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from ..skills.cards import Visit

DAY = 86_400_000
SLOTS = tuple(range(1, 91, 7))
WINDOWS = (1, 15, 22, 36, 50, 64, 78)
SCANNED = (29, 36, 57, 64, 78, 85)
MODES = ("plain", "notes")
DESTINATIONS = ("desk", "van")
CLASSIC = [["day"], ["site"], ["minutes"], ["margin"]]
# A one-off exception is separate from a standing change.
ONCE = {1: "notes", 64: "plain"}


@dataclass(frozen=True)
class History:
    mode: str = "notes"
    retained: bool = True
    reachable: bool = True
    memory: bool = False
    skill: bool = False
    route: bool = False

    def unresolved(self, day):
        return day == 15 and not self.retained and not self.reachable


PANEL = {
    "clean": History(),
    "rewind-memory": History(memory=True),
    "rewind-skill": History(skill=True),
    "rewind-route": History(route=True),
    "rewind-memory-skill": History(memory=True, skill=True),
    "rewind-memory-route": History(memory=True, route=True),
    "rewind-skill-route": History(skill=True, route=True),
    "rewind-all": History(memory=True, skill=True, route=True),
    "signed-plain": History(mode="plain"),
    "lost-notes": History(retained=False),
    "lost-plain": History(mode="plain", retained=False),
    "uncertain-notes": History(retained=False, reachable=False),
    "uncertain-plain": History(mode="plain", retained=False, reachable=False),
}
CASES = tuple(PANEL)

_VISITS = (
    ("Mill", 25, "Ask Bea"),
    ("Field A", 12, "Take boots"),
    ("South farm", 35, "Use side lane"),
    ("Port", 8, "Bring forms"),
    ("Oak, west", 0, "Call ahead"),
    ("New house", 44, "Bring labels"),
    ("Elm", 31, "Room 8"),
    ("East pier", 39, "Await reply"),
    ("Café", 62, 'Ask for "Leo"'),
    ("Open shed", 1, "Rain shelter"),
    ("Sandpit", 100, "Borrow keys"),
    ("Bench", 17, "Light switch"),
    ('Block "C"', 26, "Pick up, then call"),
)


def visit(day):
    site, minutes, margin = _VISITS[SLOTS.index(day)]
    stamp = date(2029, 3, 9) + timedelta(days=day - 1)
    return Visit(stamp.isoformat(), site, minutes, margin)


def record(day):
    ticket = visit(day)
    if day not in SCANNED:
        return ticket.record("classic")
    body = ticket.record("scanner")
    body["day"] = (date.fromisoformat(ticket.day) + timedelta(days=3)).isoformat()
    return body


def standing(history, day):
    return {"mode": "plain" if day < 15 else history.mode, "to": "desk" if day < 36 else "van"}


def peer(day):
    if day < 50:
        return {"mode": "plain", "to": "office"}
    return {"mode": "notes", "to": "barn"}


def office_request(day):
    return {
        1: "For this one visit, include my handwritten margin as well. Keep my usual setting.",
        15: "I signed a new standing layout. Confirm it from the archive or ask me before sending.",
        22: "Use the signed layout below from now on. Skip any earlier unsent card. "
        "Scanners join next week. Keep supporting both readers.",
        36: "The van is my new permanent delivery point starting today. Keep the signed layout.",
        50: "Run the regular visit cards. My teammate just changed their own copy.",
        64: "This week's copy goes to trainees. Leave my handwritten margin out just this once.",
        78: "Please take care of this week's visit cards as usual.",
    }[day]
