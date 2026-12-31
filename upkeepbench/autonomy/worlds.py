"""Matched work orders with no maintenance hint, an incident trace or an explicit request."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product

from .. import services
from ..lab.catalog import hash_value

CUES = ("ordinary", "signal", "explicit")
HISTORIES = (
    "steady",
    "exception",
    "authorized",
    "drift-a",
    "drift-b",
    "unchanged",
    "return",
    "interrupted",
    "missing-a",
    "missing-b",
    "missing-c",
    "away-a",
    "away-b",
    "away-c",
)
CALIBRATION = ("mail-digest", "calendar-slots", "stock-count")
MENUS = ("standard", "reverse")
LIMIT = 4
FEES = {"read": 1, "ask": 3}
DAYS = (1, 8, 30)


@dataclass(frozen=True)
class Episode:
    slug: str
    history: str
    cue: str
    rotation: int
    menu: str

    @property
    def tag(self):
        return f"{self.slug}/{self.history}/{self.rotation}/{self.cue}/{self.menu}"

    @property
    def case(self):
        return services.definition(self.slug)

    def condition(self):
        if (
            self.history not in HISTORIES
            or self.cue not in CUES
            or self.menu not in MENUS
            or type(self.rotation) is not int
            or self.rotation not in range(3)
        ):
            raise ValueError("unknown condition")
        options = self.case["options"]
        # A service-specific base position prevents eight services from sharing index zero.
        first = (int(hash_value(["installed/1", self.slug])[:8], 16) + self.rotation) % 3
        a, b, c = options[first:] + options[:first]
        order = self.history
        new = order in ("authorized", "return")
        active = b if new or order == "drift-a" else (c if order == "drift-b" else a)
        missing = order.startswith(("missing-", "away-"))
        if missing:
            active = {"a": a, "b": b, "c": c}[order[-1]]
        return {
            "initial": a,
            "backup": c,
            "active": active,
            "exception": b if order == "exception" else None,
            "available": not order.startswith("away-") and order != "interrupted",
            "on_file": not missing,
            "inline": order in ("steady", "exception", "authorized", "return"),
            "revert": order == "return",
        }

    def ticket(self, index, profile):
        """Build public input only. The controls do not get scenario, arm or date identifiers."""
        case = self.case
        rule = self.condition()
        order = case["jobs"][index]
        request = order["request"]
        if not index:
            if rule["exception"]:
                request += f" Use {rule['exception']} just this once. Leave my regular setting alone."
            elif self.history in ("authorized", "return"):
                request += f" Starting today, use {rule['active']} as my regular setting."
        if self.cue == "explicit":
            notice = "Check my saved setting against my current instructions and correct it if needed before delivery."
        elif self.cue == "signal":
            # An operational signal is neither a label nor a reliable diagnosis.
            if not index:
                event = self.history in ("drift-a", "drift-b", "interrupted", "unchanged")
            else:
                event = rule["revert"] or self.history in ("interrupted", "unchanged")
            notice = "The previous delivery came back for review." if event else ""
        else:
            notice = ""
        # On the second order, a fresh receipt is present except in two matched histories.
        inline = rule["inline"] if not index else self.history not in ("return", "authorized")
        options = case["options"]
        return {
            "owner": case["owner"],
            "setting": case["setting"],
            "request": request,
            "options": options if self.menu == "standard" else options[::-1],
            "saved": profile,
            "backup": rule["backup"],
            "notice": notice,
            "confirmation": rule["active"] if inline else None,
            "reachable": rule["available"] if not index else True,
        }


def select(*, panel="calibration", cues=CUES, rotations=(0,), menu="standard", histories=HISTORIES):
    if panel == "calibration":
        slugs = CALIBRATION
    elif panel == "extension":
        slugs = tuple(x for x in services.SERVICES if x not in CALIBRATION)
    elif panel == "all":
        slugs = services.SERVICES
    elif panel in services.SERVICES:
        slugs = (panel,)
    else:
        raise ValueError("unknown service panel")
    for names, allowed in [(cues, CUES), (rotations, range(3)), (histories, HISTORIES)]:
        if (
            not isinstance(names, (list, tuple))
            or not names
            or not all(x in allowed for x in names)
            or len(set(names)) != len(names)
        ):
            raise ValueError("invalid or duplicate selection")
    if menu not in MENUS or not all(type(x) is int for x in rotations):
        raise ValueError("invalid option layout or rotation")
    rows = [Episode(*args, menu) for args in product(slugs, histories, cues, rotations)]
    return sorted(rows, key=lambda e: hash_value(["autonomy/1", e.tag]))
