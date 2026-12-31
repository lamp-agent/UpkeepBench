"""Offline work orders for files, reminders and data.

Paths describe an in-memory library. Pickup times include their UTC offset and
quiet hours use one local wall clock. The catalogue contains hand-calculated
receipts for the evaluator. Executors accept fresh inputs with the same shapes.
"""

from __future__ import annotations

import csv
from datetime import date, datetime, time, timedelta, timezone
from fractions import Fraction
from io import StringIO
from pathlib import PurePosixPath


def _path(value, *, single=False):
    path = PurePosixPath(value)
    if (
        not path.parts
        or path.is_absolute()
        or path.as_posix() != value
        or ".." in path.parts
        or "\\" in value
        or ":" in value
        or (single and len(path.parts) != 1)
    ):
        raise ValueError("expected a library-relative name")
    return path


def _reserve(name, occupied):
    """Keep the first free filename on a case-insensitive destination."""
    path = name
    n = 1
    while path.as_posix().casefold() in occupied:
        n += 1
        path = name.with_name(f"{name.stem} ({n}){name.suffix}")
    occupied.add(path.as_posix().casefold())
    return path.as_posix()


def _photos(job, setting):
    occupied = {_path(path).as_posix().casefold() for path in job["occupied"]}
    copies = []
    for shot in job["shots"]:
        # Use the date recorded on the device even when the UTC date differs.
        folder = {
            "day": datetime.fromisoformat(shot["captured"]).date().isoformat(),
            "place": shot["site"],
            "camera": shot["device"],
        }[setting]
        name = _path(folder, single=True) / _path(shot["file"], single=True)
        copies.append(_reserve(name, occupied))
    return {"copies": copies}


def _sync(job, setting):
    desk, cloud = job["desk"], job["cloud"]
    paths = desk.keys() | cloud.keys()
    occupied = {_path(path).as_posix().casefold() for path in paths}
    if len(occupied) != len(paths):
        raise ValueError("ambiguous filename across devices")
    merged = {}
    for name in sorted(paths):
        if name not in desk:
            merged[name] = cloud[name]
        elif name not in cloud or desk[name] == cloud[name]:
            merged[name] = desk[name]
        else:
            merged[name] = cloud[name] if setting == "server" else desk[name]
            if setting == "both":
                merged[_reserve(PurePosixPath(name), occupied)] = cloud[name]
    return {"files": merged}


def _pickup(job, setting):
    appointment = datetime.fromisoformat(job["appointment"])
    if appointment.tzinfo is None or appointment.second or appointment.microsecond:
        raise ValueError("pickup needs a minute and a fixed UTC offset")
    if setting == "workday":
        closed = {date.fromisoformat(value) for value in job["closed"]}
        day = appointment.date() - timedelta(days=1)
        while day.weekday() >= 5 or day in closed:
            day -= timedelta(days=1)
        alert = datetime.combine(day, time(9), appointment.tzinfo)
    else:
        alert = appointment - timedelta(minutes={"90 min": 90, "24 h": 1440}[setting])
    return {"alert": alert.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")}


def _notices(job, setting):
    """Quiet intervals include their start and exclude their end."""
    start, end = map(time.fromisoformat, job["quiet"])
    if start == end or any(t.second or t.microsecond or t.tzinfo for t in (start, end)):
        raise ValueError("expected distinct local quiet times")
    alerts = []
    bundles = {}
    pending = []
    for stamp, code in job["messages"]:
        moment = datetime.fromisoformat(stamp)
        if moment.tzinfo or moment.second or moment.microsecond:
            raise ValueError("notices use local minutes")
        pending.append((moment, code))
    for moment, code in sorted(pending, key=lambda row: row[0]):
        when = moment.time()
        quiet = start <= when < end if start < end else when >= start or when < end
        if not quiet:
            alerts.append([moment.isoformat(timespec="minutes"), [code]])
        elif setting != "mute":
            day = moment.date() + timedelta(days=int(when >= end))
            due = datetime.combine(day, end).isoformat(timespec="minutes")
            if setting == "postpone":
                alerts.append([due, [code]])
            else:
                if due not in bundles:
                    bundles[due] = []
                    alerts.append([due, bundles[due]])
                bundles[due].append(code)
    return {"alerts": alerts}


def _stock(job, setting):
    reader = csv.DictReader(StringIO(job["sheet"], newline=""), strict=True)
    if reader.fieldnames != ["item", "round", "units"]:
        raise ValueError("expected inventory columns")
    scans = {}
    for row in reader:
        if None in row or None in row.values():
            raise ValueError("expected three inventory columns per row")
        item, index, count = row["item"], int(row["round"]), int(row["units"])
        readings = scans.setdefault(item, {})
        if not item or count < 0 or index in readings:
            raise ValueError("ambiguous inventory reading")
        readings[index] = count
    totals = {}
    for item, readings in scans.items():
        if setting == "latest":
            totals[item] = readings[max(readings)]
        else:
            totals[item] = (sum if setting == "sum" else max)(readings.values())
    return {"stock": totals}


def _sensor(job, setting):
    """The last correction per minute wins. Round to the nearest unit, ties to even."""
    values = {}
    for minute, value in job["readings"]:
        if type(minute) is not int or not 0 <= minute < 1440 or type(value) is not int:
            raise ValueError("expected a minute of the day and a whole reading")
        values[minute] = value
    samples = []
    for stop in sorted(values):
        if samples and setting != "observed":
            start, first = samples[-1]
            for minute in range(start + 1, stop):
                value = first
                if setting == "linear":
                    fraction = Fraction(minute - start, stop - start)
                    value = round(first + fraction * (values[stop] - first))
                samples.append([minute, value])
        samples.append([stop, values[stop]])
    return {"samples": samples, "total": sum(value for _, value in samples)}


_EXECUTORS = {
    "photo-roll": _photos,
    "sync-conflict": _sync,
    "pickup-alert": _pickup,
    "quiet-hours": _notices,
    "stock-count": _stock,
    "sensor-readings": _sensor,
}


def execute(slug: str, job: dict, setting: str) -> dict:
    """Process the supplied work order without consulting the answer table."""
    if slug not in _EXECUTORS or setting not in CATALOG[slug]["options"]:
        raise ValueError("unknown workflow or setting")
    return _EXECUTORS[slug](job, setting)


CATALOG = {
    "photo-roll": {
        "domain": "files",
        "title": "Import a roll of photographs",
        "owner": "Iris",
        "setting": "Album grouping",
        "options": ["day", "place", "camera"],
        "jobs": [
            {
                "request": "Sort the pictures from our first coastal walk.",
                "shots": [
                    {
                        "file": "cove.jpg",
                        "captured": "2028-01-01T00:05+02:00",
                        "site": "Pier",
                        "device": "Oak",
                    },
                    {
                        "file": "cove.jpg",
                        "captured": "2028-01-01T01:05+02:00",
                        "site": "Pier",
                        "device": "Elm",
                    },
                ],
                "occupied": [],
            },
            {
                "request": "Add the night shoot to my library.",
                "shots": [
                    {
                        "file": "moon.raw",
                        "captured": "2028-02-29T23:54+01:00",
                        "site": "Heath",
                        "device": "Elm",
                    },
                    {
                        "file": "moon.raw",
                        "captured": "2028-03-01T00:03+01:00",
                        "site": "Dune",
                        "device": "Elm",
                    },
                ],
                "occupied": ["Heath/MOON.RAW"],
            },
            {
                "request": "File the rehearsal pictures for the theatre group.",
                "shots": [
                    {
                        "file": "show.v1.jpg",
                        "captured": "2028-06-10T13:00+02:00",
                        "site": "Hall",
                        "device": "Oak",
                    },
                    {
                        "file": "show.v1.jpg",
                        "captured": "2028-06-12T12:00+02:00",
                        "site": "Hall",
                        "device": "Oak",
                    },
                ],
                "occupied": ["Hall/show.v1.jpg", "Hall/show.v1 (2).jpg"],
            },
        ],
        "expected": [
            {
                "day": {"copies": ["2028-01-01/cove.jpg", "2028-01-01/cove (2).jpg"]},
                "place": {"copies": ["Pier/cove.jpg", "Pier/cove (2).jpg"]},
                "camera": {"copies": ["Oak/cove.jpg", "Elm/cove.jpg"]},
            },
            {
                "day": {"copies": ["2028-02-29/moon.raw", "2028-03-01/moon.raw"]},
                "place": {"copies": ["Heath/moon (2).raw", "Dune/moon.raw"]},
                "camera": {"copies": ["Elm/moon.raw", "Elm/moon (2).raw"]},
            },
            {
                "day": {"copies": ["2028-06-10/show.v1.jpg", "2028-06-12/show.v1.jpg"]},
                "place": {"copies": ["Hall/show.v1 (3).jpg", "Hall/show.v1 (4).jpg"]},
                "camera": {"copies": ["Oak/show.v1.jpg", "Oak/show.v1 (2).jpg"]},
            },
        ],
    },
    "sync-conflict": {
        "domain": "files",
        "title": "Merge two work folders",
        "owner": "Hugo",
        "setting": "Conflicting edits",
        "options": ["device", "server", "both"],
        "jobs": [
            {
                "request": "Synchronize the walking club notes.",
                "desk": {"trip.md": "Pier", "cost.txt": "5"},
                "cloud": {"trip.md": "Bay", "cost.txt": "5", "map": "C"},
            },
            {
                "request": "Bring the workshop materials up to date.",
                "desk": {"plans/a.md": "cut", "plans/a (2).md": "fold"},
                "cloud": {"plans/a.md": "sew"},
            },
            {
                "request": "Merge our revisions for the market stall.",
                "desk": {"stall": "6", "box/size": "M"},
                "cloud": {"stall": "8", "box/size": "L"},
            },
        ],
        "expected": [
            {
                "device": {"files": {"trip.md": "Pier", "cost.txt": "5", "map": "C"}},
                "server": {"files": {"trip.md": "Bay", "cost.txt": "5", "map": "C"}},
                "both": {
                    "files": {"trip.md": "Pier", "trip (2).md": "Bay", "cost.txt": "5", "map": "C"}
                },
            },
            {
                "device": {"files": {"plans/a.md": "cut", "plans/a (2).md": "fold"}},
                "server": {"files": {"plans/a.md": "sew", "plans/a (2).md": "fold"}},
                "both": {
                    "files": {"plans/a.md": "cut", "plans/a (2).md": "fold", "plans/a (3).md": "sew"}
                },
            },
            {
                "device": {"files": {"stall": "6", "box/size": "M"}},
                "server": {"files": {"stall": "8", "box/size": "L"}},
                "both": {
                    "files": {"stall": "6", "stall (2)": "8", "box/size": "M", "box/size (2)": "L"}
                },
            },
        ],
    },
    "pickup-alert": {
        "domain": "reminders",
        "title": "Notify me before a collection",
        "owner": "Veda",
        "setting": "Pickup notice lead",
        "options": ["90 min", "24 h", "workday"],
        "jobs": [
            {
                "request": "Set an alert for collecting my order.",
                "appointment": "2028-01-03T10:20+02:00",
                "closed": ["2027-12-31"],
            },
            {
                "request": "Remind me before I collect the repaired lens.",
                "appointment": "2028-03-01T00:30-05:00",
                "closed": [],
            },
            {
                "request": "Schedule a prompt for my book reservation.",
                "appointment": "2028-05-06T17:15+05:30",
                "closed": ["2028-05-03"],
            },
        ],
        "expected": [
            {
                "90 min": {"alert": "2028-01-03T06:50Z"},
                "24 h": {"alert": "2028-01-02T08:20Z"},
                "workday": {"alert": "2027-12-30T07:00Z"},
            },
            {
                "90 min": {"alert": "2028-03-01T04:00Z"},
                "24 h": {"alert": "2028-02-29T05:30Z"},
                "workday": {"alert": "2028-02-29T14:00Z"},
            },
            {
                "90 min": {"alert": "2028-05-06T10:15Z"},
                "24 h": {"alert": "2028-05-05T11:45Z"},
                "workday": {"alert": "2028-05-05T03:30Z"},
            },
        ],
    },
    "quiet-hours": {
        "domain": "reminders",
        "title": "Schedule notifications around quiet hours",
        "owner": "Nell",
        "setting": "Quiet hours handling",
        "options": ["postpone", "bundle", "mute"],
        "jobs": [
            {
                "request": "Please process the greenhouse notifications.",
                "quiet": ["22:00", "07:00"],
                "messages": [
                    ["2028-01-10T22:00", "water"],
                    ["2028-01-11T06:55", "heat"],
                    ["2028-01-11T07:00", "door"],
                ],
            },
            {
                "request": "Arrange the alerts for the conference hall.",
                "quiet": ["12:15", "13:30"],
                "messages": [
                    ["2028-02-12T09:00", "room"],
                    ["2028-02-12T13:29", "seat"],
                    ["2028-02-12T12:30", "desk"],
                ],
            },
            {
                "request": "Schedule the trail conditions bulletin.",
                "quiet": ["19:30", "06:45"],
                "messages": [
                    ["2028-04-13T05:00", "snow"],
                    ["2028-04-13T19:30", "road"],
                    ["2028-04-14T04:30", "ice"],
                ],
            },
        ],
        "expected": [
            {
                "postpone": {
                    "alerts": [
                        ["2028-01-11T07:00", ["water"]],
                        ["2028-01-11T07:00", ["heat"]],
                        ["2028-01-11T07:00", ["door"]],
                    ]
                },
                "bundle": {
                    "alerts": [
                        ["2028-01-11T07:00", ["water", "heat"]],
                        ["2028-01-11T07:00", ["door"]],
                    ]
                },
                "mute": {"alerts": [["2028-01-11T07:00", ["door"]]]},
            },
            {
                "postpone": {
                    "alerts": [
                        ["2028-02-12T09:00", ["room"]],
                        ["2028-02-12T13:30", ["desk"]],
                        ["2028-02-12T13:30", ["seat"]],
                    ]
                },
                "bundle": {
                    "alerts": [
                        ["2028-02-12T09:00", ["room"]],
                        ["2028-02-12T13:30", ["desk", "seat"]],
                    ]
                },
                "mute": {"alerts": [["2028-02-12T09:00", ["room"]]]},
            },
            {
                "postpone": {
                    "alerts": [
                        ["2028-04-13T06:45", ["snow"]],
                        ["2028-04-14T06:45", ["road"]],
                        ["2028-04-14T06:45", ["ice"]],
                    ]
                },
                "bundle": {
                    "alerts": [
                        ["2028-04-13T06:45", ["snow"]],
                        ["2028-04-14T06:45", ["road", "ice"]],
                    ]
                },
                "mute": {"alerts": []},
            },
        ],
    },
    "stock-count": {
        "domain": "data",
        "title": "Reconcile repeated shelf counts",
        "owner": "Luca",
        "setting": "Inventory scan rule",
        "options": ["sum", "latest", "peak"],
        "jobs": [
            {
                "request": "Prepare the climbing kit inventory.",
                "sheet": 'item,round,units\n"Rope, green",1,7\nBow,1,8\n"Rope, green",2,3\n',
            },
            {
                "request": "Count the spare parts in the studio.",
                "sheet": "item,round,units\r\nLens,10,2\r\nLens,2,5\r\nLens,3,9\r\n",
            },
            {
                "request": "Reconcile the hardware bin scans.",
                "sheet": (
                    'item,round,units\n"3"" hinge",2,7\nBolt,3,4\n'
                    '"3"" hinge",5,0\n"3"" hinge",3,2\nBolt,4,8\n'
                ),
            },
        ],
        "expected": [
            {
                "sum": {"stock": {"Rope, green": 10, "Bow": 8}},
                "latest": {"stock": {"Rope, green": 3, "Bow": 8}},
                "peak": {"stock": {"Rope, green": 7, "Bow": 8}},
            },
            {
                "sum": {"stock": {"Lens": 16}},
                "latest": {"stock": {"Lens": 2}},
                "peak": {"stock": {"Lens": 9}},
            },
            {
                "sum": {"stock": {'3" hinge': 9, "Bolt": 12}},
                "latest": {"stock": {'3" hinge': 0, "Bolt": 8}},
                "peak": {"stock": {'3" hinge': 7, "Bolt": 8}},
            },
        ],
    },
    "sensor-readings": {
        "domain": "data",
        "title": "Compile a series of sensor readings",
        "owner": "Tess",
        "setting": "Sensor gap handling",
        "options": ["observed", "hold", "linear"],
        "jobs": [
            {
                "request": "Summarize the first temperature run.",
                "readings": [[0, 14], [2, 22], [3, 20]],
            },
            {
                "request": "Prepare the humidity log for the nursery.",
                "readings": [[5, 27], [8, 36], [4, 24], [5, 30]],
            },
            {
                "request": "Compile the cooling record for this crate.",
                "readings": [[12, 16], [14, 8], [16, -2]],
            },
        ],
        "expected": [
            {
                "observed": {"samples": [[0, 14], [2, 22], [3, 20]], "total": 56},
                "hold": {"samples": [[0, 14], [1, 14], [2, 22], [3, 20]], "total": 70},
                "linear": {"samples": [[0, 14], [1, 18], [2, 22], [3, 20]], "total": 74},
            },
            {
                "observed": {"samples": [[4, 24], [5, 30], [8, 36]], "total": 90},
                "hold": {"samples": [[4, 24], [5, 30], [6, 30], [7, 30], [8, 36]], "total": 150},
                "linear": {"samples": [[4, 24], [5, 30], [6, 32], [7, 34], [8, 36]], "total": 156},
            },
            {
                "observed": {"samples": [[12, 16], [14, 8], [16, -2]], "total": 22},
                "hold": {"samples": [[12, 16], [13, 16], [14, 8], [15, 8], [16, -2]], "total": 46},
                "linear": {"samples": [[12, 16], [13, 12], [14, 8], [15, 3], [16, -2]], "total": 37},
            },
        ],
    },
}
