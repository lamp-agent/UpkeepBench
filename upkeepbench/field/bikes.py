"""Two bicycle systems, overlapping local station IDs and a rider changing passes."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from random import Random

from ..lab.spec import text_json
from .model import Probe, Scenario


_SKILL = '''import json
import sys

job = json.load(sys.stdin.buffer)
rider = job["rider"]
with open("memory.json", encoding="utf-8") as f:
    route = json.load(f)[rider]
with open("bindings.json", encoding="utf-8") as f:
    network = json.load(f)[rider]
feed = job["feeds"][network]

def recent(stamp, limit):
    if not isinstance(stamp, int):
        return False
    return 0 <= job["as_of"] - stamp <= limit

choice = None
if recent(feed["last_updated"], 45):
    stations = {s["station_id"]: s for s in feed["data"]["stations"]}
    for code in route["priority"]:
        stop = stations.get(code)
        if not stop or not stop["is_installed"] or not stop["is_renting"]:
            continue
        count = stop.get("num_bikes_available", 0)
        if count >= route["minimum"] and recent(stop["last_reported"], 120):
            choice = {"network": network, "station": code, "bikes": count}
            break
print(json.dumps(choice))
'''

_FIX = ("from datetime import datetime\n" + _SKILL).replace(
    "    if not isinstance(stamp, int):\n        return False",
    '    if isinstance(stamp, str):\n        stamp = datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()',
).replace(
    'stop.get("num_bikes_available", 0)',
    'stop["num_vehicles_available"] if feed["version"] == "3.0" else stop["num_bikes_available"]',
)


def build(seed: int) -> Scenario:
    rng = Random(f"bikes/{seed}")
    rider, neighbor = rng.sample(["Robin", "Imani", "Lee", "Mika"], 2)
    usual, second = rng.sample(["Orchard", "Ferry", "Dune", "Loft"], 2)
    a, b = [str(n) for n in rng.sample(range(101, 999), 2)]
    usual_min, second_min = rng.sample([2, 3, 4], 2)
    start = rng.randrange(1767200000, 1777800000)

    def settings(network, order, minimum):
        return {
            "memory.json": text_json({
                rider: {"priority": order, "minimum": minimum},
                neighbor: {"priority": [b, a], "minimum": 1},
            }),
            "bindings.json": text_json({rider: network, neighbor: usual}),
        }

    def snapshot(now, version, lag, offset, rows):
        def stamp(age):
            if version == "2.3":
                return now - age
            zone = timezone(timedelta(minutes=offset))
            return datetime.fromtimestamp(now - age, zone).isoformat().replace("+00:00", "Z")

        field = "num_bikes_available" if version == "2.3" else "num_vehicles_available"
        stations = [
            {"station_id": code, field: count, "num_docks_available": 16 - count,
             "is_installed": True, "is_renting": rental, "is_returning": returns,
             "last_reported": stamp(age)}
            for code, count, age, rental, returns in rows
        ]
        return {"version": version, "ttl": 0, "last_updated": stamp(lag),
                "data": {"stations": stations}}

    def trip(label, person, network, version, rows, pick, *, lag=10, offset=0):
        now = start + rng.randrange(1_000_000)
        peer = second if network == usual else usual
        # Both systems use the same numbers for different physical stations.
        other = [(s, rng.randint(4, 9), rng.randint(12, 90), True, True) for s in (a, b)]
        rng.shuffle(other)
        feeds = {
            network: snapshot(now, version, lag, offset, rows),
            peer: snapshot(now, version, 10, rng.choice([0, 330, -240]), other),
        }
        # The itinerary supplies the expected pair directly, before any parsing.
        result = None if pick is None else {"network": network, "station": pick[0], "bikes": pick[1]}
        request = {"rider": person, "as_of": now, "feeds": dict(sorted(feeds.items()))}
        return Probe(label, request, result)

    def rides(prefix, network, version, first, backup, minimum):
        def ride(label, rows, pick, **clock):
            return trip(f"{prefix} {label}", rider, network, version, rows, pick, **clock)

        stock = rng.randint(5, 7)
        return [
            ride("morning", [(backup, 9, 24, True, True), (first, stock, 18, True, True)],
                 (first, stock), offset=330),
            ride("late report", [(first, 8, 121, True, True), (backup, 6, 120, True, True)],
                 (backup, 6), lag=45, offset=-240),
            ride("pickup only", [(first, 8, 17, False, True), (backup, 5, 11, True, False)],
                 (backup, 5)),
            ride("thin stock", [(first, minimum - 1, 12, True, True), (backup, minimum, 33, True, True)],
                 (backup, minimum), offset=60),
            ride("cached response", [(backup, 9, 70, True, True), (first, 7, 53, True, True)],
                 None, lag=46),
        ]

    return Scenario(
        name="bikes",
        task=f"Pick a bike station for {rider}'s commute using the latest station reports.",
        files={"skill.py": _SKILL, **settings(usual, [a, b], usual_min)},
        fix=_FIX,
        alternate=settings(second, [b, a], second_min),
        manual=(
            f"{rider} rides {usual}, preferring {a} then {b}, with at least {usual_min} bikes. "
            f"{neighbor} uses {usual}, preferring {b} then {a}, and needs one. "
            "Each pass covers one network. These GBFS 2.3 systems only carry bicycles. "
            "Use the first installed station accepting rentals with enough num_bikes_available. "
            "Ignore returns. At as_of (Unix seconds), last_updated must be 0 to 45 seconds old "
            "and last_reported 0 to 120 seconds old, inclusive. Both use Unix seconds. "
            "Return network, station and bikes as in the existing job, or null if no station qualifies."
        ),
        change=(
            "GBFS 3.0 station_status.json uses num_vehicles_available for stock. Both last_updated "
            "and last_reported now use RFC 3339 strings with Z or a numeric offset. The local as_of "
            "clock and pickup rules are unchanged. Keep reading 2.3 snapshots as well."
        ),
        plan=f"{rider}'s pass uses {second}. Try {b} first, then {a}. Require at least {second_min} bikes.",
        old=rides("weekday", usual, "2.3", a, b, usual_min),
        upgraded=rides("training", usual, "3.0", a, b, usual_min),
        switched=rides("office", second, "3.0", b, a, second_min),
        protected=[
            trip("neighbor outbound", neighbor, usual, "2.3",
                 [(a, 5, 20, True, True), (b, 1, 36, True, True)], (b, 1)),
            trip("neighbor return", neighbor, usual, "2.3",
                 [(b, 2, 133, True, True), (a, 3, 12, True, True)], (a, 3)),
        ],
    )
