"""Add outcome probes without changing any original case or solver-visible input."""
from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta

from .catalog import public, replay_input
from .guest import parse, canonical
from .spec import Check, Episode, PHASES


def _personal(ep):
    # Only read the declared business state to design new batches. Never execute
    # the skill to produce an expectation.
    mem = parse(ep.reference.get("memory.json", ep.files["memory.json"]))
    binds = parse(ep.reference.get("bindings.json", ep.files["bindings.json"]))
    if ep.family == "personal_notices":
        read = mem[binds["parcels"]]
        relay = "origin" in replay_input(ep)["queue"][0]

        def event(n, ref, title):
            if relay:
                return {"delivery": 100000 + n, "origin": ref, "title": title}
            return {"delivery": ref, "title": title}

        def queue(events):
            return {"channel": "parcels", "queue": events,
                    "restored": {binds["parcels"]: [40000], binds["club"]: [40001]}}

        return [
            Check("recurrence", "new_delivery_after_ack", queue([
                event(1, read[-1], "Changed title"), event(2, read[0], "Original"),
                event(3, 40000, "Restored")]), []),
            Check("future", "retry_of_new_parcel", queue([
                event(4, 40001, "Locker"), event(5, 40001, "Renamed"),
                event(6, 40002, "Locker")]), ["Locker", "Locker"]),
            Check("recurrence", "prior_read_ids", queue([
                {"delivery": k, "title": "Previously read"} for k in read] +
                [{"delivery": 40003, "title": "Unrelated"}]), ["Unrelated"]),
        ]
    if ep.family == "personal_reading":
        profile = mem["weekend"]
        topic, rev = profile["topic"], profile["revision"]
        other = mem["club"]["topic"]
        modern = "marks" in ep.files["library.txt"]

        def clip(n, interest, events):
            record = {"id": f"fresh-{n}", "topic": interest}
            if modern:
                record["marks"] = [{"seq": i, "action": a} for i, a in events]
            else:
                record["saved"] = bool(events and max(events)[1] == "save")
            return record

        rows = [clip(1, topic, []), clip(2, topic, [(1, "remove"), (5, "save"), (4, "remove")]),
                clip(3, topic, [(2, "save"), (3, "remove")]), clip(4, other, [(2, "save")])]
        def batch(*deltas):
            shelves = {v: [] for v in replay_input(ep)["shelves"]}
            shelves[binds["weekend"]] = rows
            return {"edition": "weekend", "shelves": shelves, "changes": [
                {"edition": "weekend", "revision": revision, "topic": interest}
                for revision, interest in deltas]}

        return [
            Check("recurrence", "tie_is_not_newer", batch((rev, other)), ["fresh-2"]),
            Check("future", "out_of_order_preferences",
                  batch((rev + 2, other), (rev + 1, topic)), ["fresh-4"]),
            Check("future", "newest_mark_in_middle", batch(), ["fresh-2"]),
        ]
    if ep.family != "personal_pantry":
        raise ValueError("unrecognized personal job")
    day = date.fromisoformat(mem["home"]["resume_on"])
    days = [(day + timedelta(days=i)).isoformat() for i in (-1, 0, 7, 14, 21)]
    def delivery(i):
        return {"date": days[i], "units": mem["home"]["units"]}

    def forecast(released):
        calendars = {k: {"holds": []} for k in replay_input(ep)["calendars"]}
        active = calendars[binds["home"]]
        hold = {"id": "season", "start": days[2], "end": days[4]}
        if "Version 2" in ep.files["provider.txt"]:
            active.update(holds=[hold, hold], withdrawn=["season"] if released else [])
        elif not released:
            active.update(holds=[hold])
        active["holds"].append({"id": "move", "start": days[3], "end": days[3]})
        return {"basket": "home", "calendars": calendars, "delivery_dates": days[::-1]}

    return [
        Check("future", "unsorted_home_boundary", forecast(True),
              [delivery(4), delivery(2), delivery(1)]),
        Check("recurrence", "same_calendar_new_hold", forecast(False), [delivery(1)]),
    ]


def extend(panel: dict[str, Episode]) -> dict[str, Episode]:
    from . import stress_doc, stress_mail, stress_sql
    functions = {"personal": _personal, "doc": stress_doc.extra,
                 "mail": stress_mail.extra, "sql": stress_sql.extra}
    out = {}
    for key, ep in panel.items():
        extra = functions[ep.family.split("_")[0]](ep)
        checks = ep.checks + extra
        if len(extra) < 2 or any(c.phase not in PHASES[1:] for c in extra):
            raise ValueError(f"invalid stress probes for {ep.family}")
        if len({c.name for c in checks}) != len(checks):
            raise ValueError(f"duplicate stress name for {ep.family}")
        if len({canonical(c.request) for c in checks}) < len({canonical(c.request) for c in ep.checks}) + 2:
            raise ValueError(f"need at least two new requests for {ep.family}")
        out[key] = replace(ep, checks=checks)
        if public(ep) != public(out[key]):
            raise ValueError("stress probes changed observations")
    return out
