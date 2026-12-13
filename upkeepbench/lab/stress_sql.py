"""Supplemental SQL checks derived from the signed business notes.

The expected values describe the constructed transactions directly. Neither
the installed programs nor their reference replacements supply the answers.
"""
from __future__ import annotations

from datetime import date, timedelta
import re

from .spec import Check, Episode

__all__ = ["extra"]


def _read(ep: Episode, filename: str, pattern: str) -> str:
    matches = re.findall(pattern, ep.files[filename])
    if len(matches) != 1:
        raise ValueError(f"expected one match in {filename} for {pattern!r}")
    return matches[0]


def _appointments(ep: Episode) -> list[Check]:
    desk = _read(ep, "reception.txt", r"move to (\w+) for all visitors")
    stream = _read(ep, "sync.txt", r"appointments from (\w+)")
    mirror = _read(ep, "sync.txt", r"(\w+) is retained for the visitor sandbox")
    primary = _read(ep, "sync.txt", r"greatest (revision|received) per booking")
    start = date.fromisoformat(ep.files["shift.log"][:10])

    def day(n):
        return (start + timedelta(days=n)).isoformat()

    def visit(code, offset, clock, major, minor, *, station=desk, state="booked", feed=stream):
        rev, seq = (major, minor) if primary == "revision" else (minor, major)
        return dict(booking=code, desk=station, starts=f"{day(offset)}T{clock}",
                    state=state, revision=rev, received=seq, stream=feed)

    def slot(code, clock):
        return {"booking": code, "time": clock}

    return [
        # The newest change in the right stream wins even when it moves a
        # booking off the report day. The sandbox cannot cancel a live slot.
        Check("future", "midnight visitor transfers", dict(session="visitors", day=day(6), changes=[
            visit("K81", 6, "23:59", 3, 91),
            visit("K82", 6, "00:00", 5, 8),
            visit("K82", 6, "00:00", 9, 99, state="off", feed=mirror),
            visit("K81", 7, "00:00", 4, 7),
            visit("K83", 6, "00:01", 6, 3),
            visit("K83", 5, "23:59", 6, 2),
        ]), [slot("K82", "00:00"), slot("K83", "00:01")]),
        # Two tied primary keys resolve in opposite directions. The third
        # booking moves away despite an older update arriving in the batch.
        Check("recurrence", "visitor reinstatement and transfer out",
              dict(session="visitors", day=day(26), changes=[
                  visit("K91", 26, "11:20", 7, 9, state="off"),
                  visit("K92", 26, "11:10", 7, 9),
                  visit("K93", 26, "11:30", 8, 1, station="C7"),
                  visit("K91", 26, "11:20", 7, 8),
                  visit("K92", 26, "11:10", 7, 8, state="off"),
                  visit("K93", 26, "11:30", 7, 99),
              ]), [slot("K92", "11:10")]),
        Check("protected", "kiosk reboot and cancellation", dict(session="staff", day=day(9),
              rolls={"oak": [
                  ["S81", "C7", day(9), "09:10", "-", 1, 23],
                  ["S82", "C7", day(9), "10:10", "+", 9, 24],
                  ["S81", "C7", day(9), "09:10", "+", 8, 22],
                  ["S82", "C7", day(9), "10:30", "+", 8, 24],
              ]}), [slot("S82", "10:10")]),
        Check("protected", "kiosk overnight moves", dict(session="staff", day=day(12),
              rolls={"oak": [
                  ["S91", "C7", day(12), "23:59", "+", 1, 11],
                  ["S92", "C7", day(12), "00:00", "+", 2, 13],
                  ["S91", "C7", day(13), "00:00", "+", 2, 12],
                  ["S93", desk, day(12), "07:00", "+", 3, 14],
              ]}), [slot("S92", "00:00")]),
    ]


def _stock(ep: Episode) -> list[Check]:
    sku = _read(ep, "stores.txt", r"Count ([\w-]+) beginning")
    packing = _read(ep, "stores.txt", r"([\w-]+) now goes to packing")
    queue = _read(ep, "dock.txt", r"Follow (\w+) for dispatch")
    shadow = _read(ep, "dock.txt", r"(\w+) records the staging estimate")
    key = _read(ep, "dock.txt", r"identifies the original (entry|receipt)")

    def posting(n, qty, *, receipt=None, source=queue, item=sku, undo=None):
        return dict(entry=f"J{n}", receipt=receipt or f"P{n + 30}", sku=item,
                    change=qty, queue=source, reverses=undo[key] if undo else None)

    returned = posting(1, -5)
    first = posting(2, -4, receipt="P77")
    second = posting(3, -4, receipt="P77")
    withdrawn = posting(4, 13)
    pick = posting(5, -6)
    retained = posting(6, 8)
    cancel = posting(7, 0, undo=withdrawn)
    return [
        # A shared receipt does not merge two distinct picks. The return
        # reaches the final queue after its withdrawal.
        Check("future", "shared receipt and early withdrawal", dict(
            section="dispatch", opening=13, events=[
                posting(8, 0, undo=returned), first, posting(9, 15, item=packing),
                second, returned, first.copy(), posting(10, 19, source=shadow),
            ]), {"on_hand": 13 - 4 - 4}),
        Check("recurrence", "staging withdrawal after recount", dict(
            section="dispatch", opening=17, events=[
                retained, cancel, posting(11, 0, source=shadow, undo=retained),
                pick, posting(12, 0, undo=pick), withdrawn, cancel.copy(),
                posting(13, -3), withdrawn.copy(),
            ]), {"on_hand": 17 + 8 - 3}),
        Check("protected", "annex repeated equal picks", dict(
            section="annex", opening=11, tapes={"yard": [
                "B61|X-8|-4", "B62|X-8|-4", "B63|X-8|+2", "B61|X-8|-4",
            ]}), {"on_hand": 11 - 4 - 4 + 2}),
        Check("protected", "annex unrelated stock only", dict(
            section="annex", opening=0, tapes={"yard": ["B71|X-3|+16", "B72|X-3|-5"]}),
              {"on_hand": 0}),
    ]


def _tariffs(ep: Episode) -> list[Check]:
    plan = _read(ep, "contract.txt", r"move to plan (\w+) immediately")
    backup = _read(ep, "contract.txt", r"Plan (\w+) remains available")
    change = _read(ep, "contract.txt", r"shared cutoff as the (first|last) day")
    field = _read(ep, "manifest.txt", r"Bill by (origin|destination)")
    other = "destination" if field == "origin" else "origin"
    start = date.fromisoformat(ep.files["audit.log"][:10])

    def day(n):
        return (start + timedelta(days=n)).isoformat()

    def load(code, n, boxes, area, remote):
        return {"waybill": code, "shipped": day(n), "boxes": boxes, field: area, other: remote}

    def price(lo, hi, cents, zone, contract=plan):
        return {"from": day(lo), "until": day(hi) if hi is not None else None,
                "cents": cents, "zone": zone, "plan": contract}

    def slip(code, n, hub, gate):
        return [code, day(n).replace("-", ""), {"hub": hub, "gate": gate}]

    # The middle rate lasts one day. The contract determines which cutoff
    # receives it, while depot changes always start the incoming rate.
    early, late = (132, 85) if change == "first" else (97, 132)
    north, south = (91, 115) if change == "first" else (77, 140)
    return [
        Check("future", "consecutive parcel cutoffs", dict(account="parcel", loads=[
            load("W81", 15, 2, "north", "south"), load("W82", 16, 3, "north", "south"),
            load("W83", 17, 1, "north", "south"), load("W84", 14, 4, "north", "south"),
        ], prices=[
            price(16, None, 85, "north"), price(1, None, 61, "south"),
            price(1, 15, 97, "north"), price(1, None, 149, "north", backup),
            price(15, 16, 132, "north"),
        ]), {"W81": 2 * early, "W82": 3 * late, "W83": 85, "W84": 4 * 97}),
        Check("recurrence", "two routes change on the same day", dict(account="parcel", loads=[
            load("W91", 61, 3, "south", "north"), load("W92", 62, 1, "north", "south"),
            load("W91", 61, 2, "north", "south"), load("W93", 60, 1, "south", "north"),
        ], prices=[
            price(61, None, 91, "north"), price(41, 61, 140, "south"),
            price(41, None, 111, "south", backup), price(41, 61, 77, "north"),
            price(61, None, 115, "south"), price(41, None, 155, "north", backup),
        ]), {"W91": 3 * south + 2 * north, "W92": 91, "W93": 140}),
        Check("protected", "depot two boxes on one waybill", dict(account="depot", slips=[
            slip("D81", 11, "bay", "road"), slip("D82", 11, "road", "bay"),
            slip("D81", 11, "bay", "road"),
        ], prices=[
            price(1, None, 53, "road", "local"), price(1, None, 72, "bay", "local"),
            price(1, None, 91, "bay"),
        ]), {"D81": 2 * 72, "D82": 53}),
        Check("protected", "depot short rate window", dict(account="depot", slips=[
            slip("D91", 21, "bay", "road"), slip("D92", 22, "bay", "road"),
            slip("D93", 23, "bay", "road"),
        ], prices=[
            price(22, 23, 58, "bay", "local"), price(23, None, 75, "bay", "local"),
            price(1, 22, 94, "bay", "local"), price(1, None, 122, "road", "local"),
        ]), {"D91": 94, "D92": 58, "D93": 75}),
    ]


def extra(ep: Episode) -> list[Check]:
    """Return additional checks without modifying the base episode."""
    return {
        "sql_appointments": _appointments,
        "sql_stock": _stock,
        "sql_tariffs": _tariffs,
    }[ep.family](ep)
