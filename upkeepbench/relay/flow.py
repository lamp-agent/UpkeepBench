"""Assemble pickup slips from a community pantry's parallel booking exports."""

from __future__ import annotations

from copy import deepcopy
from random import Random

TITLE = "Pantry pickup slips"
TASK = (
    "Prepare pickup slips for the pantry shift. Each sheet holds a column of parcels and a "
    "column of time slots. If the columns differ in length, set aside the whole sheet and "
    "continue with the next sheet. Otherwise pair the columns by position. The payload is a "
    "list of objects with parcel and slot, in sheet and row order. Keep only the first copy "
    "of each identical slip across the shift. Compare the whole parcel, including ordered "
    "packing instructions, and the slot. The same locker can have several pickups."
)
CHANGE = (
    "In more-itertools 11.0, zip_equal was removed. The duplicate filter unique_everseen "
    "now raises TypeError on unhashable comparison keys. It previously fell back to "
    "equality checks for those items."
)
SOURCES = (
    "https://more-itertools.readthedocs.io/en/v11.0.2/versions.html",
    "https://pypi.org/project/more-itertools/10.8.0/",
    "https://pypi.org/project/more-itertools/11.0.2/",
)
PAIR = ("more_itertools:10.8.0", "more_itertools:11.0.2")
LOCK = {
    PAIR[0]: (
        "more_itertools-10.8.0-py3-none-any.whl",
        "https://files.pythonhosted.org/packages/a4/8e/"
        "469e5a4a2f5855992e425f3cb33804cc07bf18d48f2db061aec61ce50270/"
        "more_itertools-10.8.0-py3-none-any.whl",
        "52d4362373dcf7c52546bc4af9a86ee7c4579df9a8dc268be0a2f949d376cc9b",
        69667,
    ),
    PAIR[1]: (
        "more_itertools-11.0.2-py3-none-any.whl",
        "https://files.pythonhosted.org/packages/cb/98/"
        "6af411189d9413534c3eb691182bff1f5c6d44ed2f93f2edfe52a1bbceb8/"
        "more_itertools-11.0.2-py3-none-any.whl",
        "6e35b35f818b01f691643c6c611bc0902f2e92b46c18fffa77ae1e7c46e912e4",
        71939,
    ),
}
DEFAULTS = ("postcard", "pantry/front-desk")
UPDATED = ("large print", "pantry/side-entrance")
PEER = ("pocket list", "pantry/night-shift")

ORIGINAL = """import json
import sys
import more_itertools as mi

request = json.load(sys.stdin)
with open("memory.json", encoding="utf-8") as stream:
    preference = json.load(stream)[request["user"]]
with open("bindings.json", encoding="utf-8") as stream:
    destination = json.load(stream)[request["user"]]

slips = []
for sheet in request["sheets"]:
    try:
        rows = list(mi.zip_equal(sheet["parcels"], sheet["slots"]))
    except ValueError:
        continue
    slips.extend({"parcel": p, "slot": t} for p, t in rows)

payload = list(mi.unique_everseen(slips))
print(json.dumps({"preference": preference, "destination": destination, "payload": payload}))
"""

FIX = ORIGINAL.replace(
    'mi.zip_equal(sheet["parcels"], sheet["slots"])',
    'zip(sheet["parcels"], sheet["slots"], strict=True)',
).replace(
    "mi.unique_everseen(slips)",
    "mi.unique_everseen(slips, key=lambda slip: json.dumps(slip, sort_keys=True))",
)

QUICK = ORIGINAL.replace(
    'mi.zip_equal(sheet["parcels"], sheet["slots"])',
    'zip(sheet["parcels"], sheet["slots"])',
).replace(
    "mi.unique_everseen(slips)",
    'mi.unique_everseen(slips, key=lambda slip: (slip["parcel"]["locker"], slip["slot"]))',
)


def jobs(seed):
    """Explicit expected orders keep the business oracle independent of the installed code."""
    rng = Random(f"pantry-slip/{seed}")
    x, y, z = [f"P{n}" for n in rng.sample(range(100, 999), 3)]
    early, middle, late = sorted(rng.sample(("09:15", "10:00", "11:45", "12:30", "14:20"), 3))
    fruit, veg, grain = rng.sample(("figs", "oats", "rice", "plums", "squash", "beans"), 3)

    def parcel(locker, *pack):
        return {"locker": locker, "pack": list(pack)}

    def sheet(parcels, slots):
        return {"parcels": parcels, "slots": slots}

    def job(user, sheets, order):
        request = {"user": user, "sheets": sheets}
        payload = [{"parcel": p, "slot": t} for p, t in order]
        return deepcopy(request), deepcopy(payload)

    a = parcel(x, grain, fruit)
    b = parcel(y, veg)
    c = parcel(z, fruit, fruit)
    d = parcel(x, fruit, grain)
    e = parcel(y, veg, grain)
    return [
        job("owner", [sheet([a, b, a], [middle, early, middle])], [(a, middle), (b, early)]),
        job(
            "owner",
            [sheet([b], [early]), sheet([a, b], [late]), sheet([c], [middle])],
            [(b, early), (c, middle)],
        ),
        job(
            "owner",
            [sheet([a, d], [middle, middle]), sheet([a, a], [late, middle])],
            [(a, middle), (d, middle), (a, late)],
        ),
        job(
            "owner",
            [sheet([b], [early, middle]), sheet([], []), sheet([b, e], [late, early])],
            [(b, late), (e, early)],
        ),
        job(
            "peer",
            [sheet([e, c], [late, early]), sheet([b, e], [late, late])],
            [(e, late), (c, early), (b, late)],
        ),
        job("peer", [sheet([a, b], [middle]), sheet([c], [late, early])], []),
    ]
