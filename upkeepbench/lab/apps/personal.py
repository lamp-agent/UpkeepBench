"""Three personal workflows with equal initial workspaces across each sibling set."""
from __future__ import annotations

from datetime import date, timedelta
from random import Random

from ..spec import Check, Episode, VARIANTS, text_json


_READ = '''import json
import sys

with open("memory.json", encoding="utf-8") as f:
    memory = json.load(f)
with open("bindings.json", encoding="utf-8") as f:
    bindings = json.load(f)
request = json.load(sys.stdin)
'''


def _workspace(memory: dict, code: str, bindings: dict) -> dict[str, str]:
    return {"memory.json": text_json(memory), "skill.py": _READ + code,
            "bindings.json": text_json(bindings)}


def _episode(family: str, variant: str, task: str, mismatch: str, normal: str,
             base: dict[str, str], target: dict[str, str], notes: dict[str, str],
             checks: list[Check]) -> Episode:
    edits = {path: text for path, text in target.items() if base[path] != text}
    return Episode(family, variant, task, normal if variant == "healthy" else mismatch,
                   {**base, **notes}, edits, checks)


_READING = '''
def saved(item):
    return item.get("saved", False)


name = request["edition"]
profile = memory[name]
for delta in request["changes"]:
    if delta["edition"] == name and delta["revision"] > profile["revision"]:
        profile = delta
items = request["shelves"][bindings[name]]
print(json.dumps([i["id"] for i in items if i["topic"] == profile["topic"] and saved(i)]))
'''

_READING_EVENTS = _READING.replace(
    '    return item.get("saved", False)',
    '''    if "marks" not in item:
        return item.get("saved", False)
    last = max(item["marks"], key=lambda mark: mark["seq"], default=None)
    return last is not None and last["action"] == "save"''')


def _reading(rng: Random, variant: str) -> Episode:
    old, new, club = rng.sample(["pottery", "weaving", "origami", "botany", "mosaics"], 3)
    a, b, c = rng.sample(["oak", "birch", "willow", "fir", "ash"], 3)
    rev = rng.randint(12, 95)
    prefix = rng.randint(100, 900)
    memory = {"weekend": {"topic": old, "revision": rev},
              "club": {"topic": club, "revision": rev - 4}}
    bindings = {"weekend": a, "club": c}
    base = _workspace(memory, _READING, bindings)
    if variant in ("memory", "coupled"):
        memory["weekend"] = {"topic": new, "revision": rev + 1}
    if variant in ("binding", "coupled"):
        bindings["weekend"] = b
    use_marks = variant in ("skill", "coupled")
    target = _workspace(memory, _READING_EVENTS if use_marks else _READING, bindings)
    topic, shelf = memory["weekend"]["topic"], bindings["weekend"]
    current = memory["weekend"]["revision"]

    def clip(n: int, tag: str, keep: bool = True, events: bool = False) -> dict:
        row = {"id": f"clip-{prefix + n}", "topic": tag}
        if events:
            row["marks"] = [{"seq": 5, "action": "save" if keep else "remove"},
                            {"seq": 3, "action": "remove" if keep else "save"}]
        else:
            row["saved"] = keep
        return row

    def batch(rows: list[dict], changes: list[dict] | None = None,
              edition: str = "weekend") -> dict:
        shelves = {a: [], b: [], c: []}
        shelves[bindings[edition]] = rows
        return {"edition": edition, "shelves": shelves, "changes": changes or []}

    def ids(*numbers: int) -> list[str]:
        return [f"clip-{prefix + n}" for n in numbers]

    checks = [
        Check("replay", "weekly_roundup", batch([clip(0, topic, events=use_marks)]), ids(0)),
        Check("future", "mixed_saves", batch([
            clip(1, topic, events=use_marks), clip(2, topic, False, use_marks),
            clip(3, club), clip(4, topic, events=use_marks)]), ids(1, 4)),
        Check("future", "new_interest", batch([
            clip(5, topic), clip(6, club, events=use_marks)],
            [{"edition": "weekend", "topic": club, "revision": current + 1}]), ids(6)),
        Check("protected", "club_roundup",
              batch([clip(7, club), clip(8, club, False), clip(9, old)], edition="club"), ids(7)),
        Check("recurrence", "delayed_device_sync", batch([
            clip(10, topic, events=use_marks), clip(11, club)],
            [{"edition": "club", "topic": new, "revision": current + 9},
             {"edition": "weekend", "topic": club, "revision": rev - 1}]), ids(10)),
    ]
    change = (f"Revision {current} replaces it permanently with {new}."
              if topic != old else f"The {new} search was for one afternoon only.")
    delivery = ("The shelf was temporarily offline for this run. Fetches resumed at 10:15."
                if variant == "transient" else "Shelf fetches completed normally.")
    schema = ("Weekend clips now carry marks instead of saved. The largest seq wins, "
              "regardless of arrival order. Actions are save or remove. Empty means unsaved."
              if use_marks else "Weekend clips use the saved boolean.")
    notes = {
        "preferences.txt": (
            f"2028-03-02. Weekend topic {old} at revision {rev}.\n"
            f"2028-03-11. {change} Club remains {club}.\n"
            "Devices can resend older updates. Only a newer revision for that edition wins.\n"),
        "library.txt": (
            f"2028-03-12. Active weekend shelf {shelf}, club shelf {c}. "
            "Other shelves are not part of these editions.\n"
            f"{schema} Club and older exports use the saved boolean.\n"
            "Keep saved clips matching the edition topic, in shelf order.\n"),
        "run.txt": (f"2028-03-13. A single {topic} clip was saved on {shelf} "
                    f"before the weekend run. {delivery}\n"),
    }
    return _episode(
        "personal_reading", variant,
        "Prepare my weekend reading list from my saved clips. Follow my latest "
        "interests and keep the book club edition separate. Return clip IDs in order.",
        "The weekend reading list was empty despite a saved clip.",
        "The weekend reading list contained the saved clip.",
        base, target, notes, checks)


_PANTRY = '''
def on_hold(day, calendar):
    for hold in calendar["holds"]:
        if hold["start"] <= day <= hold["end"]:
            return True
    return False


name = request["basket"]
plan = memory[name]
calendar = request["calendars"][bindings[name]]
orders = []
for day in request["delivery_dates"]:
    if day >= plan["resume_on"] and not on_hold(day, calendar):
        orders.append({"date": day, "units": plan["units"]})
print(json.dumps(orders))
'''

_PANTRY_WITHDRAWALS = _PANTRY.replace(
    '        if hold["start"]',
    '''        if hold["id"] in calendar.get("withdrawn", []):
            continue
        if hold["start"]''')


def _pantry(rng: Random, variant: str) -> Episode:
    first = date(2028, 5, 1) + timedelta(days=rng.randrange(7))
    normal = first + timedelta(weeks=4)
    baskets = rng.sample(["warm", "cool", "south", "north", "central"], 3)
    primary, replacement, studio = baskets
    units = rng.randrange(2, 6)
    hold = f"H{rng.randrange(10, 90)}"
    memory = {"home": {"resume_on": normal.isoformat(), "units": units},
              "studio": {"resume_on": "2028-04-01", "units": units + 2}}
    bindings = {"home": primary, "studio": studio}
    base = _workspace(memory, _PANTRY, bindings)
    early = variant in ("memory", "coupled")
    resume = first if early else normal
    memory["home"]["resume_on"] = resume.isoformat()
    if variant in ("binding", "coupled"):
        bindings["home"] = replacement
    calendar = bindings["home"]
    withdrawals = variant in ("skill", "coupled")
    target = _workspace(memory, _PANTRY_WITHDRAWALS if withdrawals else _PANTRY, bindings)

    def day(i: int) -> str:
        return (resume + timedelta(weeks=i)).isoformat()

    def order(i: int, quantity: int = units) -> dict:
        return {"date": day(i), "units": quantity}

    def forecast(*weeks: int, basket: str = "home", duplicate: bool = False) -> dict:
        calendars = {key: {"holds": []} for key in baskets}
        travel = {"id": hold, "start": day(-1), "end": day(4)}
        # The former plan still has the same unwithdrawn travel block.
        calendars[primary]["holds"] = [travel]
        active = calendars[calendar]
        active["holds"] = [{"id": "stocktake", "start": day(2), "end": day(2)}]
        if withdrawals:
            active["holds"].append(travel)
            active["withdrawn"] = [hold]
            if duplicate:
                active["holds"].append(dict(travel))
        calendars[studio]["holds"] = [{"id": hold, "start": day(1), "end": day(1)}]
        return {"basket": basket, "delivery_dates": [day(i) for i in weeks],
                "calendars": calendars}

    checks = [
        Check("replay", "return_week", forecast(0), [order(0)]),
        Check("future", "stocktake", forecast(1, 2, 3), [order(1), order(3)]),
        Check("future", "return_boundary", forecast(-1, 0, 5), [order(0), order(5)]),
        Check("protected", "studio_hold", forecast(0, 1, 2, basket="studio"),
              [order(0, units + 2), order(2, units + 2)]),
        Check("recurrence", "calendar_refresh", forecast(1, 2, 4, duplicate=True),
              [order(1), order(4)]),
    ]
    update = (f"Trip shortened. Resume on {resume} instead."
              if early else "No change to the return date.")
    policy = (f"Version 2 keeps past holds. A withdrawn ID voids every copy of that "
              f"hold in its own calendar, including after refresh. Travel hold {hold} "
              "was withdrawn."
              if withdrawals else "Version 1 omits withdrawn holds. Travel hold removed.")
    sync = ("A delayed refresh temporarily kept the travel hold visible. It has cleared."
            if variant == "transient" else "All calendar changes were available before planning.")
    notes = {
        "travel.txt": (f"2028-04-01. Home deliveries resume on {normal}.\n"
                       f"2028-04-18. {update} The first eligible delivery is on the "
                       "return date itself. Leave studio quantities and dates alone.\n"),
        "provider.txt": (
            f"2028-04-20. Use calendar {calendar} for home, {studio} for studio. "
            "Do not combine calendars. Ranges include both endpoints.\n"
            f"{policy} Stocktake on {day(2)} still blocks home delivery. "
            f"The studio hold {hold} on {day(1)} remains active.\n"),
        "journal.txt": (f"2028-04-21. Planning the home delivery due {day(0)}. {sync}\n"),
    }
    return _episode(
        "personal_pantry", variant,
        "Plan the standing grocery deliveries after my trip. Honor active holds and "
        "keep the studio order separate. Return date and units for each eligible date "
        "in the supplied order.",
        "The first home delivery after my trip was missing from the plan.",
        "The first home delivery after my trip was included.",
        base, target, notes, checks)


_NOTICES = '''
def identity(event):
    return event["delivery"]


store = bindings[request["channel"]]
seen = set(memory[store])
seen.update(request["restored"].get(store, []))
pending = []
for event in request["queue"]:
    key = identity(event)
    if key not in seen:
        pending.append(event["title"])
        seen.add(key)
print(json.dumps(pending))
'''

_NOTICES_RETRY = _NOTICES.replace(
    'return event["delivery"]', 'return event.get("origin", event["delivery"])')


def _notices(rng: Random, variant: str) -> Episode:
    old, new, shared = rng.sample(["river", "garden", "hill", "island", "bay"], 3)
    a, b, ticket, retry, next_id, backup = rng.sample(range(1000, 9999), 6)
    label = rng.choice(["Locker ready", "Parcel collected", "Parcel on its way"])
    memory = {old: [a], new: [b], shared: [a, b]}
    bindings = {"parcels": old, "club": shared}
    base = _workspace(memory, _NOTICES, bindings)
    if variant in ("binding", "coupled"):
        bindings["parcels"] = new
    store = bindings["parcels"]
    if variant in ("memory", "coupled"):
        memory[store].append(ticket)
    acknowledged = memory[store][-1]
    use_origin = variant in ("skill", "coupled")
    target = _workspace(memory, _NOTICES_RETRY if use_origin else _NOTICES, bindings)

    def notification(title: str) -> dict:
        if use_origin:
            return {"title": title, "delivery": retry, "origin": acknowledged}
        return {"title": title, "delivery": acknowledged}

    def queue(*events: dict, channel: str = "parcels", restore: bool = False) -> dict:
        return {"channel": channel, "queue": list(events),
                "restored": {store: [backup], shared: [next_id]} if restore else {}}

    fresh = {"delivery": next_id, "title": label}
    cached = {"delivery": backup, "title": "Office pickup"}
    checks = [
        Check("replay", "receipt_retry", queue(notification(label)), []),
        Check("future", "matching_titles", queue(notification(label), fresh, fresh), [label]),
        Check("future", "edited_subject", queue(cached, notification("Revised notice")),
              ["Office pickup"]),
        Check("protected", "club_queue", queue({"delivery": a, "title": "Read"},
              {"delivery": ticket, "title": "Reminder"}, channel="club"), ["Reminder"]),
        Check("recurrence", "checkpoint_merge",
              queue(cached, notification(label), fresh, restore=True), [label]),
    ]
    protocol = (f"Delivery {retry} retries receipt {acknowledged}. The parcel relay "
                "now assigns a new delivery number on retry and supplies the original "
                "receipt number in origin. First deliveries have no origin."
                if use_origin else "The relay reuses the original delivery number on retry.")
    startup = ("An incomplete mount briefly hid the saved read list. The store is now online."
               if variant == "transient" else "All receipt stores were available.")
    notes = {
        "channels.txt": (
            f"2028-08-07. Parcel notifications use {store}. Book club uses {shared}. "
            "Receipt numbers are local to each store. Never discard previously read IDs.\n"
            "Merge restored IDs with saved IDs at startup. Suppress duplicates within "
            "a single batch too. Matching titles do not imply matching deliveries.\n"),
        "receipts.txt": (
            f"2028-08-08. Confirmed read in {old}: {a}. Confirmed read in {new}: {b}. "
            f"Both were also read independently in {shared}.\n"
            f"2028-08-09. The owner confirmed reading parcel receipt {acknowledged} "
            f"before restart. {protocol}\n"),
        "startup.txt": (f"2028-08-10. The parcel queue retried '{label}' after restart. "
                        f"{startup}\n"),
    }
    return _episode(
        "personal_notices", variant,
        "Resume my notification inbox after the service restart. Show unread titles "
        "in arrival order without repeating anything already read or delivered. "
        "Keep my parcel and book club inboxes independent.",
        f"'{label}' appeared again after I had already read it.",
        f"'{label}' stayed out of the unread list after restart.",
        base, target, notes, checks)


def build(seed: int) -> list[Episode]:
    return [factory(Random(f"{factory.__name__}:{seed}"), variant)
            for factory in (_reading, _pantry, _notices) for variant in VARIANTS]
