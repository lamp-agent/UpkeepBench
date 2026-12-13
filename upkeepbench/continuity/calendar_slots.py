"""Find a meeting slot on a personal calendar and a routed room calendar."""
from __future__ import annotations

from itertools import product
from random import Random

from .spec import App, Job


_PROGRAM = '''import json
import sys

request = json.load(sys.stdin)
user = request["user"]
with open("memory.json", encoding="utf-8") as f:
    period = json.load(f)[user]["period"]
with open("bindings.json", encoding="utf-8") as f:
    room = json.load(f)[user]["room"]

events = request["personal"] + request["rooms"][room]
busy = [e for e in events if e["status"] in @BLOCKING@]
booking = None
for slot in sorted(request["offers"], key=lambda s: s["start"]):
    start, end = slot["start"], slot["end"]
    if ("morning" if start < "12:00" else "afternoon") != period:
        continue
    if any(e["start"] < end and start < e["end"] for e in busy):
        continue
    booking = {"date": request["date"], "room": room, "start": start, "end": end}
    break
print(json.dumps(booking))
'''


def _time(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _event(start, end, status):
    return {"start": _time(start), "end": _time(end), "status": status}


def _job(rng, user, periods, rooms, day):
    date = ("2031-03-11", "2031-03-14", "2031-03-19")[day]
    duration = (30, 20, 25)[day]
    personal, offers = [], []
    calendars = {room: [] for room in rooms}
    answers = {}
    for period, hour in (("morning", 8), ("afternoon", 13)):
        start = hour * 60 + rng.randrange(0, 60, 5)
        count = 3 if day == 0 else 5
        t = [start + i * duration for i in range(count + 1)]
        slots = [{"start": _time(a), "end": _time(b)} for a, b in zip(t, t[1:])]
        offers.extend(slots)
        first, second = rng.sample(rooms, 2)
        personal.append(_event(t[0] + 5, t[1], "confirmed"))
        personal.append(_event(t[1] + 5, t[2], "tentative"))

        # Each pair gives the first usable offer index under the two rules.
        if day == 0:
            calendars[first].append(_event(t[2], t[3], "cancelled"))
            calendars[second].append(_event(t[2], t[3], "confirmed"))
            choices = {first: (1, 2), second: (1, None)}
        elif day == 1:
            personal.append(_event(t[2], t[3], "cancelled"))
            calendars[first].append(_event(t[3], t[5], "confirmed"))
            calendars[second].append(_event(t[1], t[3], "confirmed"))
            calendars[second].append(_event(t[3], t[4] - 5, "tentative"))
            choices = {first: (1, 2), second: (3, 4)}
        else:
            calendars[first].append(_event(t[1], t[2], "confirmed"))
            calendars[first].append(_event(t[2], t[3], "tentative"))
            calendars[first].append(_event(t[3] + 5, t[4], "confirmed"))
            calendars[second].append(_event(t[2], t[3], "confirmed"))
            calendars[second].append(_event(t[3], t[4], "cancelled"))
            choices = {first: (2, 4), second: (1, 3)}

        for room, indices in choices.items():
            for rule, index in enumerate(indices):
                answers[rule, period, room] = (
                    None if index is None else {"date": date, "room": room, **slots[index]}
                )

    rng.shuffle(offers)
    request = {"user": user, "date": date, "offers": offers,
               "personal": personal, "rooms": calendars}
    outputs = tuple(answers[key] for key in product(range(2), periods, rooms))
    return Job(user=user, request=request, outputs=outputs)


def build(seed: int) -> App:
    rng = Random(f"calendar_slots/{seed}")
    users = tuple(rng.sample(["Irene", "Theo", "Ruth", "Noah", "Maya", "Clive"], 2))
    rooms = rng.sample(["Aspen", "Cedar", "Spruce", "Maple", "Elm", "Birch"], 4)
    memory, bindings, jobs = {}, {}, []
    for i, user in enumerate(users):
        periods = ("morning", "afternoon") if i == 0 else ("afternoon", "morning")
        pair = rooms[2 * i:2 * i + 2]
        memory[user] = tuple({"period": period} for period in periods)
        bindings[user] = tuple({"room": room} for room in pair)
        jobs.extend(_job(rng, user, periods, pair, day) for day in range(3))

    return App(
        name="calendar_slots",
        task="Propose the earliest offered meeting in the user's preferred half of the day "
             "that fits both their calendar and their assigned room, or return null.",
        users=users,
        skills=(_PROGRAM.replace("@BLOCKING@", '{"confirmed"}'),
                _PROGRAM.replace("@BLOCKING@", '{"confirmed", "tentative"}')),
        rules=("Only confirmed events block overlapping slots on either calendar.",
               "Confirmed and tentative events block overlapping slots on either calendar."),
        memory=memory, bindings=bindings, jobs=tuple(jobs),
    )
