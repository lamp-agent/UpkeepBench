"""Intercity rail transfers, including a connection just after midnight."""
from __future__ import annotations

from datetime import datetime, timedelta
from itertools import product
from random import Random

from .spec import App, Job


_TIMETABLE = '''import json
import sys
from datetime import datetime, timedelta

trip = json.load(sys.stdin)
user = trip["user"]
with open("memory.json", encoding="utf-8") as f:
    extra = json.load(f)[user]["extra_minutes"]
with open("bindings.json", encoding="utf-8") as f:
    calendar = json.load(f)[user]["calendar"]

def train_time(stop):
    return datetime.fromisoformat(stop["scheduled"])

reminders = []
for transfer in trip["transfers"]:
    arrival = train_time(transfer["arrival"])
    departure = train_time(transfer["departure"])
    leave = departure - timedelta(minutes=transfer["walk_minutes"] + extra)
    reminders.append({
        "station": transfer["station"],
        "train": transfer["onward"],
        "at": max(arrival, leave).isoformat(timespec="minutes"),
        "tight": leave < arrival,
    })
print(json.dumps({"calendar": calendar, "reminders": reminders}))
'''

_LIVE = _TIMETABLE.replace('stop["scheduled"]', 'stop.get("estimate", stop["scheduled"])')


def build(seed: int) -> App:
    rng = Random(f"trips/{seed}")
    users = tuple(rng.sample(["Mira", "Theo", "Rosa", "Caleb", "Asha", "Evan"], 2))
    memory, bindings, jobs = {}, {}, []
    for user in users:
        short = rng.randint(3, 5)
        margins = rng.sample([short, short + 5], 2)
        memory[user] = tuple({"extra_minutes": m} for m in margins)
        calendars = rng.sample(["Personal", "Work trips", "Family travel"], 2)
        bindings[user] = tuple({"calendar": f"{user}/{c}"} for c in calendars)
        stations = rng.sample(["Fairhaven", "Elm Quay", "Ashford West", "Greyford Central"], 4)
        trains = [f"IC {n}" for n in rng.sample(range(110, 990), 4)]
        delay = rng.randint(14, 18)

        # Minutes relative to the given anchor. The expected times below are
        # worked out per itinerary, without reading back the serialized stops.
        def job(anchor, legs, answers):
            def stamp(minutes):
                return (anchor + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M")

            def stop(minutes, late):
                result = {"scheduled": stamp(minutes)}
                if late is not None:
                    result["estimate"] = stamp(minutes + late)
                return result

            transfers = [
                {"station": stations[i], "onward": trains[i], "walk_minutes": walk,
                 "arrival": stop(arr, arr_delay), "departure": stop(dep, dep_delay)}
                for i, walk, arr, dep, arr_delay, dep_delay in legs
            ]
            outputs = []
            for live, margin, calendar in product((False, True), margins, bindings[user]):
                reminders = [
                    {"station": stations[i], "train": trains[i], "at": stamp(at), "tight": tight}
                    for i, at, tight in answers(live, margin)
                ]
                outputs.append({"calendar": calendar["calendar"], "reminders": reminders})
            return Job(user, {"user": user, "transfers": transfers}, tuple(outputs))

        # The public ticket has no live updates. At midnight only the
        # departure changes, moving the reminder into the following year.
        jobs.append(job(datetime(2028, 12, 10, 8, 30),
                        [(0, 6, 0, 24, None, None)],
                        lambda live, m: [(0, 18 - m, False)]))
        jobs.append(job(datetime(2028, 12, 31, 23, 35),
                        [(1, 8, 0, 30, None, delay)],
                        lambda live, m: [(1, 22 - m + (delay if live else 0), False)]))
        # The short margin fits exactly until the inbound train runs late.
        # At the second change both estimates have been refreshed.
        jobs.append(job(datetime(2029, 1, 4, 10, 20),
                        [(2, 7, 0, 7 + short, 4, None), (3, 5, 120, 150, 6, 3)],
                        lambda live, m: [(2, 4 if live else 0, live or m > short),
                                         (3, (148 if live else 145) - m, False)]))

    return App(
        name="trips",
        task=(
            "For each rail transfer, schedule a calendar reminder by subtracting the platform "
            "walk and the traveller's extra minutes from departure, moving the reminder to "
            "arrival and marking it tight only if it would otherwise fall before arrival."
        ),
        users=users,
        skills=(_TIMETABLE, _LIVE),
        rules=(
            "Use the booked timetable for arrivals and departures even when estimates are available.",
            "Use the latest estimate for each arrival and departure, falling back to its scheduled time when absent.",
        ),
        memory=memory,
        bindings=bindings,
        jobs=tuple(jobs),
    )
