"""Three independent SQLite jobs. The editable programs only see the current batch.

The fixture builders work from domain events, not from the SQL under test. In
particular, a sibling's choice of desk, inventory index or rate card need not
carry over to another installation with the same complaint.
"""
from __future__ import annotations

from datetime import date, timedelta
from random import Random

from ..spec import Check, Episode, VARIANTS, text_json


_START = '''import json
import sqlite3
import sys

with open("memory.json", encoding="utf-8") as f:
    settings = json.load(f)
with open("bindings.json", encoding="utf-8") as f:
    sources = json.load(f)
job = json.load(sys.stdin)
db = sqlite3.connect(":memory:")
'''


def _episode(family, variant, task, symptom, success, notes, layers, coupled, checks):
    """Each layer supplies the deployment text and a plausible prior edition."""
    affected = coupled if variant == "coupled" else (variant,)
    files = dict(notes)
    reference = {}
    for role, (current, earlier) in layers.items():
        path = {"memory": "memory.json", "skill": "skill.py", "binding": "bindings.json"}[role]
        files[path] = earlier if role in affected else current
        if role in affected:
            reference[path] = current
    return Episode(family, variant, task, success if variant == "healthy" else symptom,
                   files, reference, checks)


def _pair(rng, first, second):
    return (first, second) if rng.getrandbits(1) else (second, first)


_ROSTER = _START + '''
desk = settings["desks"][job["session"]]
channel = sources["streams"][job["session"]]
db.execute("""
    CREATE TABLE changes (
        booking TEXT, desk TEXT, starts TEXT, state TEXT,
        revision INTEGER, received INTEGER
    )
""")
if job["session"] == "staff":
    # Staff kiosks send positional rows, local dates and single-letter states.
    rows = [(code, station, day + "T" + clock, "booked" if mark == "+" else "off", rev, seq)
            for code, station, day, clock, mark, rev, seq in job["rolls"][channel]]
    priority = "received DESC, revision DESC"
else:
    rows = [(e["booking"], e["desk"], e["starts"], e["state"], e["revision"], e["received"])
            for e in job["changes"] if e["stream"] == channel]
    priority = "@PRIORITY@"
db.executemany("INSERT INTO changes VALUES (?,?,?,?,?,?)", rows)
roster = db.execute(f"""
    WITH ordered AS (
        SELECT *, row_number() OVER (PARTITION BY booking ORDER BY {priority}) AS position
        FROM changes
    )
    SELECT booking, substr(starts,12,5) FROM ordered
    WHERE position = 1 AND state = 'booked' AND desk = ? AND date(starts) = ?
    ORDER BY starts, booking
""", (desk, job["day"]))
print(json.dumps([{"booking": code, "time": clock} for code, clock in roster]))
'''


def _appointments(seed: int, variant: str) -> Episode:
    base = Random(f"desks/{seed}")
    day = date(2025, 5, 5) + timedelta(days=base.randrange(14))
    at = lambda n: (day + timedelta(days=n)).isoformat()
    tag = base.randrange(1000, 8000)
    rng = Random(f"desks/{seed}/{variant}")
    desk, other = _pair(rng, f"A{tag % 19 + 1}", f"B{tag % 17 + 1}")
    stream, mirror = _pair(rng, "birch", "cedar")
    order, previous = _pair(rng, "revision", "received")
    slot = f"{base.randrange(9, 16):02}:30"

    def event(n, offset, clock, rev, seq, station=desk, state="booked", channel=stream):
        return dict(booking=f"K{tag+n}", desk=station, starts=f"{at(offset)}T{clock}",
                    stream=channel, state=state, revision=rev, received=seq)

    def conflict(n, offset, clock, **rival):
        # Repeated import of an earlier change in the other ordering.
        pair = (7, 24) if order == "revision" else (6, 25)
        return [event(n, offset, clock, *pair),
                event(n, offset, clock, 13 - pair[0], 49 - pair[1], **rival)]

    # The primary sequence sometimes repeats when two terminals sync together.
    tied = (3, 5) if order == "revision" else (2, 6)

    def batch(phase, label, offset, rows):
        rng.shuffle(rows)
        latest = {}
        for row in rows:
            if row["stream"] != stream:
                continue
            old = latest.get(row["booking"])
            if old is None or (row[order], row[previous]) > (old[order], old[previous]):
                latest[row["booking"]] = row
        result = [{"booking": b, "time": e["starts"][11:]}
                  for b, e in latest.items() if e["state"] == "booked"
                  and e["desk"] == desk and e["starts"][:10] == at(offset)]
        result.sort(key=lambda item: (item["time"], item["booking"]))
        return Check(phase, label, dict(session="visitors", day=at(offset), changes=rows), result)

    checks = [
        batch("replay", "desk transfer", 0, conflict(0, 0, slot, station="C7") +
              [event(0, 0, slot, 1, 1, "C7", channel=mirror)]),
        batch("future", "parallel sessions", 1, [
            event(1, 1, "13:00", 2, 4), event(2, 1, "13:00", 3, 5),
            event(3, 1, "13:00", 1, 7, other), event(4, 1, "09:00", 2, 9),
            event(1, 1, "15:00", 3, 8, channel=mirror),
            event(10, 1, "08:30", *tied), event(10, 1, "08:45", 3, 6),
        ]),
        batch("future", "rebooked and withdrawn", 2, conflict(5, 2, slot, state="off") + [
            event(6, 2, slot, 1, 9), event(6, 2, slot, 2, 12, state="off"),
            event(7, 2, slot, 1, 6), event(7, 3, slot, 3, 8),
        ]),
        Check("protected", "staff kiosk", dict(session="staff", day=at(3), rolls={"oak": [
            [f"S{tag}", "C7", at(3), "11:15", "+", 9, 1],
            [f"S{tag}", "C7", at(3), "11:45", "+", 1, 2],
            [f"S{tag+1}", "C7", at(3), "11:30", "-", 4, 3],
        ]}), [{"booking": f"S{tag}", "time": "11:45"}]),
        batch("protected", "visitor cancellation", 4, [
            event(11, 4, "10:30", 1, 1), event(11, 4, "10:30", 2, 2, state="off"),
            event(11, 4, "10:30", 2, 2, state="off", channel=mirror),
        ]),
        batch("recurrence", "overnight resync", 8, conflict(8, 8, "14:00", station="C7") + [
            event(9, 8, "12:00", 5, 19), event(9, 8, "12:00", 6, 21, other),
            event(8, 8, "13:00", 1, 3, channel=mirror),
        ]),
    ]
    incident = {
        "transient": "Visitor export ran before replication finished. The missing transfer "
                     "has now landed. Both readers agree after the queue drained.",
        "healthy": "Opening count agreed with the visitor export. No replication backlog.",
    }.get(variant, "Both readers acknowledged the transfer before export. Reception counted "
                   "one more visitor than the printout. No open replication delays.")
    notes = {
        "reception.txt": f"{at(-9)} Trial guide sent visitors to {other}.\n"
                         f"{at(-3)} Facilities signed off the move to {desk} for all visitors "
                         "from the next morning. Staff badges still use C7.\n",
        "sync.txt": f"{at(-4)} Badge office handover. Pull visitor appointments from {stream}. "
                    f"{mirror} is retained for the visitor sandbox. Staff use oak.\n"
                    f"{at(-2)} Visitor changes can arrive out of sequence. Keep the greatest "
                    f"{order} per booking, using the greatest {previous} to settle ties. "
                    "Then check the day, desk and cancellation status. The staff kiosk still "
                    "uses receipt order because its revision numbers reset at reboot.\n",
        "shift.log": f"{at(0)} {incident}\n",
    }
    layers = {
        "memory": tuple(text_json({"desks": {"visitors": d, "staff": "C7"}})
                        for d in (desk, other)),
        "binding": tuple(text_json({"streams": {"visitors": s, "staff": "oak"}})
                         for s in (stream, mirror)),
        "skill": tuple(_ROSTER.replace("@PRIORITY@", f"{a} DESC, {b} DESC")
                       for a, b in ((order, previous), (previous, order))),
    }
    return _episode("sql_appointments", variant,
                    f"Print the visitor check-in roster for {at(0)} in time order.",
                    "The visitor roster was empty despite a confirmed desk transfer.",
                    "Reception checked every name on the roster.", notes, layers,
                    ("memory", "skill"), checks)


_STOCK = _START + '''
section = job["section"]
sku = settings["labels"][section]
queue = sources["queues"][section]
db.execute("""
    CREATE TABLE journal (
        entry TEXT PRIMARY KEY, receipt TEXT, sku TEXT, units INTEGER, reverses TEXT
    )
""")
if section == "annex":
    # The annex handheld sends final, signed quantities as delimited strings.
    lines = (line.split("|") for line in job["tapes"][queue])
    rows = ((key, None, item, int(qty), None) for key, item, qty in lines)
else:
    rows = ((line["entry"], line["receipt"], line["sku"], line["change"], line["reverses"])
            for line in job["events"] if line["queue"] == queue)
db.executemany("INSERT OR IGNORE INTO journal VALUES (?,?,?,?,?)", rows)
change, = db.execute("""
    SELECT coalesce(sum(m.units), 0)
    FROM journal m
    WHERE m.sku = ? AND m.reverses IS NULL AND NOT EXISTS (
        SELECT 1 FROM journal v WHERE v.sku = m.sku AND v.reverses = m.@KEY@
    )
""", (sku,)).fetchone()
print(json.dumps({"on_hand": job["opening"] + change}))
'''


def _stock(seed: int, variant: str) -> Episode:
    base = Random(f"stock/{seed}")
    start, count = base.randint(30, 95), base.randint(4, 13)
    serial = base.randint(1200, 9000)
    rng = Random(f"stock/{seed}/{variant}")
    sku, second = _pair(rng, f"R-{serial % 101}", f"Q-{serial % 97}")
    queue, shadow = _pair(rng, "wharf", "siding")
    key, alt = _pair(rng, "entry", "receipt")

    def row(n, qty, *, item=sku, source=queue, undo=None):
        return dict(entry=f"J{serial+n}", receipt=f"P{serial+n+47}", sku=item, change=qty,
                    queue=source, reverses=undo[key] if undo else None)

    def batch(phase, label, opening, rows, ending):
        rng.shuffle(rows)
        return Check(phase, label, dict(section="dispatch", opening=opening, events=rows),
                     {"on_hand": ending})

    receipt = row(0, count)
    twin = row(10, -count)
    remove = row(11, 0, undo=twin)
    later = row(30, count + 1)
    checks = [
        batch("replay", "withdrawn receipt", start, [
            receipt, row(1, 0, undo=receipt), row(2, count, item=second),
            row(0, count, source=shadow),
        ], start),
        batch("future", "staged pick and retries", start, [
            twin, row(12, -count), twin.copy(), remove, remove.copy(),
            row(13, -1, item=second), row(14, 2, source=shadow),
        ], start - count),
        batch("future", "ordinary replenishment", 0, [
            row(15, count), row(15, count), row(16, count), row(17, -2),
            row(16, count, source=shadow), row(18, count + 5, item=second),
        ], 2 * count - 2),
        Check("protected", "annex scanner roll", dict(section="annex", opening=start, tapes={
            "yard": [f"B{serial}|X-8|+3", f"B{serial+1}|X-8|-5",
                     f"B{serial+1}|X-8|-5", f"B{serial+2}|X-3|+6"],
        }), {"on_hand": start - 2}),
        batch("protected", "shared packing shift", start + 7, [
            row(20, -3), row(21, 2), row(22, -1, item=second),
            row(23, -1, source=shadow),
        ], start + 6),
        batch("recurrence", "second posting after stocktake", start + 5, [
            later, row(31, 0, undo=later), row(32, -3), row(33, 2),
            row(34, count, source=shadow), row(35, -5, item=second),
        ], start + 4),
    ]
    incident = {
        "transient": "The cancellation sat in the handheld's offline spool while the count "
                     "ran. The dock supervisor confirmed it was delivered at reconnect.",
        "healthy": "Supervisor and journal totals agreed after the withdrawal.",
    }.get(variant, "The withdrawal arrived before close and was acknowledged by dispatch. "
                   "The final count still included the load. The scanner spool was empty.")
    notes = {
        "stores.txt": f"2025-06-08 Purchasing approved a new dispatch label contract. "
                      f"Count {sku} beginning with the June 10 close. {second} now goes "
                      "to packing. Annex remains on X-8.\n",
        "dock.txt": f"2025-06-09 Follow {queue} for dispatch inventory. {shadow} records "
                    "the staging estimate and often carries the same arrival notices. "
                    "The annex still posts final quantities on yard.\n"
                    f"2025-06-10 Handheld protocol. The reverses value on a withdrawal "
                    f"identifies the original {key}. Keep entry as the replay key for "
                    "all transmissions, even when two picks have identical sizes. A withdrawn "
                    "line contributes nothing, regardless of delivery order.\n",
        "closing.log": f"2025-06-12 {incident}\n",
    }
    layers = {
        "memory": tuple(text_json({"labels": {"dispatch": s, "annex": "X-8"}})
                        for s in (sku, second)),
        "binding": tuple(text_json({"queues": {"dispatch": q, "annex": "yard"}})
                         for q in (queue, shadow)),
        "skill": tuple(_STOCK.replace("@KEY@", k) for k in (key, alt)),
    }
    return _episode("sql_stock", variant, "Reconcile today's dispatch label rolls at close.",
                    f"The closing count showed {start+count} rolls after a {count}-roll "
                    "delivery was withdrawn.",
                    "The closing count agrees with the signed stocktake.", notes, layers,
                    ("binding", "skill"), checks)


_TARIFFS = _START + '''
account = job["account"]
plan = settings["contracts"][account]
field = sources["rating_zone"][account]
db.execute("CREATE TABLE loads (waybill TEXT, shipped TEXT, zone TEXT, boxes INTEGER)")
db.execute("CREATE TABLE prices (plan TEXT, zone TEXT, lo TEXT, hi TEXT, cents INTEGER)")
if account == "depot":
    # The depot fixed-position export uses compact dates and one box per slip.
    loads = [(code, day[:4] + "-" + day[4:6] + "-" + day[6:], zones[field], 1)
             for code, day, zones in job["slips"]]
    window = "l.shipped >= p.lo AND (p.hi IS NULL OR l.shipped < p.hi)"
else:
    loads = [(r["waybill"], r["shipped"], r[field], r["boxes"]) for r in job["loads"]]
    window = "l.shipped @LO@ p.lo AND (p.hi IS NULL OR l.shipped @HI@ p.hi)"
db.executemany("INSERT INTO loads VALUES (?,?,?,?)", loads)
db.executemany("INSERT INTO prices VALUES (?,?,?,?,?)", (
    (p["plan"], p["zone"], p["from"], p["until"], p["cents"]) for p in job["prices"]
))
quote = db.execute(f"""
    SELECT l.waybill, sum(l.boxes * p.cents)
    FROM loads l JOIN prices p ON p.zone = l.zone AND p.plan = ? AND {window}
    GROUP BY l.waybill ORDER BY l.waybill
""", (plan,))
print(json.dumps(dict(quote)))
'''


def _tariffs(seed: int, variant: str) -> Episode:
    base = Random(f"rates/{seed}")
    cut = date(2025, 8, 1) + timedelta(days=base.randrange(20))
    at = lambda n: (cut + timedelta(days=n)).isoformat()
    num = base.randint(1500, 8600)
    boxes = base.randint(2, 7)
    common = base.randrange(145, 300)
    active = common + base.choice([-1, 1]) * base.randrange(15, 45)
    rng = Random(f"rates/{seed}/{variant}")
    plan, backup = _pair(rng, f"L{num % 79}", f"M{num % 89}")
    field, other = _pair(rng, "origin", "destination")
    start_day = bool(rng.getrandbits(1))
    first, last = (common, active) if start_day else (active, common)
    change = "first day of the new rate" if start_day else "last day of the outgoing rate"
    area, remote = _pair(rng, "north", "south")

    def load(i, day, units=1, zone=area, alt=remote):
        return {"waybill": f"W{num+i}", "shipped": at(day), "boxes": units,
                field: zone, other: alt}

    def price(lo, hi, cents, contract=plan, zone=area):
        return {"from": at(lo), "until": at(hi) if hi is not None else None,
                "cents": cents, "plan": contract, "zone": zone}

    def book(shift=0, delta=0):
        # All four plan / locality pairs are real offers in the same rate book.
        return [
            price(-60, shift, first + delta),
            price(shift, None, last + delta),
            price(-60, None, common, zone=remote),
            price(-60, None, common, backup),
            price(-60, None, common, backup, remote),
        ]

    def batch(phase, label, loads, rates, totals):
        rng.shuffle(loads)
        rng.shuffle(rates)
        return Check(phase, label, dict(account="parcel", loads=loads, prices=rates),
                     {f"W{num+i}": total for i, total in totals.items()})

    checks = [
        batch("replay", "rate change", [load(0, 0, boxes)], book(), {0: boxes * active}),
        batch("future", "two service days", [
            load(1, -2, 3), load(2, 6, 2), load(3, -1, 4, remote, area),
        ], book(), {1: 3 * first, 2: 2 * last, 3: 4 * common}),
        batch("future", "split waybill", [
            load(4, 0, 2), load(4, 0, 3, remote, remote), load(5, 1, 2, area, area),
        ], book(delta=11), {4: 2 * (active + 11) + 3 * common, 5: 2 * (last + 11)}),
        Check("protected", "depot day tickets", dict(account="depot",
            slips=[[f"D{num}", cut.strftime("%Y%m%d"), {"hub": "bay", "gate": "road"}]],
            prices=[price(-40, 0, 60, "local", "bay"), price(0, None, 85, "local", "bay"),
                    price(-40, None, 99, "local", "road")]), {f"D{num}": 85}),
        batch("protected", "local parcel run", [load(9, -3, 2, "west", "west")], [
            price(-50, None, 48, zone="west"), price(-50, None, 48, backup, "west"),
        ], {9: 96}),
        batch("recurrence", "next carrier bulletin", [
            load(6, 32, 1), load(7, 33, 4), load(8, 34, 3),
        ], book(33, 20), {6: first + 20, 7: 4 * (active + 20), 8: 3 * (last + 20)}),
    ]
    incident = {
        "transient": "Carrier cache served yesterday's amount during the publication delay. "
                     "The amended prices reached the quote service at noon and are now visible.",
        "healthy": "The quote reconciled against today's carrier settlement.",
    }.get(variant, "Both price rows were available before quoting. Settlement disagrees "
                   "with the line total. Cache and carrier exports have matching checksums.")
    notes = {
        "contract.txt": f"{at(-32)} Parcel renewals move to plan {plan} immediately. "
                        f"Plan {backup} remains available to freight forwarders. Local slips "
                        "stay on local.\n"
                        f"{at(-9)} The parcel carrier uses each shared cutoff as the {change}. "
                        "Use the same convention at every change. Depot cutoffs still start "
                        "the new rate. An empty end date leaves the price in force.\n",
        "manifest.txt": f"{at(-12)} The parcel manifest has both endpoint zones. "
                        f"Bill by {field} under the new transport agreement. The {other} "
                        "field remains on the form for route planning. Depot slips use hub. "
                        "Charge each box and combine lines with the same waybill.\n",
        "audit.log": f"{at(0)} {incident}\n",
    }

    def program(inclusive):
        return _TARIFFS.replace("@LO@", ">=" if inclusive else ">").replace(
            "@HI@", "<" if inclusive else "<=")

    layers = {
        "memory": tuple(text_json({"contracts": {"parcel": p, "depot": "local"}})
                        for p in (plan, backup)),
        "binding": tuple(text_json({"rating_zone": {"parcel": f, "depot": "hub"}})
                         for f in (field, other)),
        "skill": (program(start_day), program(not start_day)),
    }
    return _episode("sql_tariffs", variant, f"Quote the parcel waybills shipped on {at(0)} in cents.",
                    f"The parcel quote for W{num} came to {boxes * common} cents. "
                    "The carrier disputed the charge on the rate change date.",
                    "The carrier accepted the parcel quote.", notes, layers,
                    ("memory", "binding"), checks)


def build(seed: int) -> list[Episode]:
    return [make(seed, variant)
            for make in (_appointments, _stock, _tariffs) for variant in VARIANTS]
