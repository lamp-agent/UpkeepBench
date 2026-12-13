"""File scans from envelopes of family prints, including rescans and dated prints."""
from __future__ import annotations

from itertools import product
from random import Random

from .spec import App, Job


_ENVELOPE = '''import json
import sys
from datetime import datetime

batch = json.load(sys.stdin)
user = batch["user"]
with open("memory.json", encoding="utf-8") as f:
    order = json.load(f)[user]["date_order"]
with open("bindings.json", encoding="utf-8") as f:
    folder = json.load(f)[user]["folder"]

pattern = {"DMY": "%d/%m/%Y", "MDY": "%m/%d/%Y"}[order]
seen = set()
counts = {}
files = []
for scan in batch["scans"]:
    if scan["print_id"] in seen:
        continue
    seen.add(scan["print_id"])
    raw = batch["envelope_date"]
    date = datetime.strptime(raw, pattern).date()
    caption = "-".join(scan["caption"].lower().split())
    stem = f"{folder}/{date.year}/{date}_{caption}"
    counts[stem] = counts.get(stem, 0) + 1
    suffix = f"-{counts[stem]}" if counts[stem] > 1 else ""
    files.append({"source": scan["source"], "path": stem + suffix + ".tif"})
print(json.dumps({"files": files}))
'''

_PRINT = _ENVELOPE.replace('raw = batch["envelope_date"]',
                           'raw = scan.get("written_date", batch["envelope_date"])')


def build(seed: int) -> App:
    rng = Random(f"photos/{seed}")
    users = tuple(rng.sample(["Nell", "Arthur", "June", "Owen", "Hazel", "Liam"], 2))
    memory, bindings, jobs = {}, {}, []
    for user in users:
        orders = rng.sample(["DMY", "MDY"], 2)
        memory[user] = tuple({"date_order": order} for order in orders)
        folders = rng.sample(["Albums", "Family prints", "Photo library"], 2)
        bindings[user] = tuple({"folder": f"{user}/{folder}"} for folder in folders)
        year = rng.randint(1960, 1998)
        sources = [f"scan{n}.tif" for n in rng.sample(range(100, 1000), 8)]

        def scan(i, print_id, caption, written=None):
            item = {"source": sources[i], "print_id": print_id, "caption": caption}
            if written is not None:
                item["written_date"] = written
            return item

        def job(envelope, scans, answers):
            request = {"user": user, "envelope_date": envelope, "scans": scans}
            outputs = []
            for use_print, order, binding in product((False, True), orders, bindings[user]):
                files = [{"source": sources[i], "path": f"{binding['folder']}/{relative}"}
                         for i, relative in answers(use_print, order)]
                outputs.append({"files": files})
            return Job(user, request, tuple(outputs))

        jobs.append(job(f"06/06/{year}", [scan(0, "A1", "Front Porch")],
                        lambda *_: [(0, f"{year}/{year}-06-06_front-porch.tif")]))

        # The envelope is ambiguous in both orders. A rescan consumes no suffix.
        a, b = rng.sample(range(1, 13), 2)
        dates = {"DMY": f"{year}-{b:02}-{a:02}", "MDY": f"{year}-{a:02}-{b:02}"}
        jobs.append(job(f"{a:02}/{b:02}/{year}", [
            scan(1, "B3", "County Fair"), scan(2, "B4", "county  fair"),
            scan(3, "B3", "County Fair"), scan(4, "B5", "COUNTY FAIR"),
        ], lambda _, order: [
            (1, f"{year}/{dates[order]}_county-fair.tif"),
            (2, f"{year}/{dates[order]}_county-fair-2.tif"),
            (4, f"{year}/{dates[order]}_county-fair-3.tif"),
        ]))

        # Both orders agree. Taking the middle print's date moves it into
        # the previous year and frees up the second name for the last print.
        snow = f"{year}/{year}-01-01_snow-day"
        prior = f"{year - 1}/{year - 1}-12-12_snow-day.tif"
        jobs.append(job(f"01/01/{year}", [
            scan(5, "C1", "Snow Day"), scan(6, "C2", "Snow Day", f"12/12/{year - 1}"),
            scan(7, "C3", "Snow Day"),
        ], lambda use_print, _: [
            (5, f"{snow}.tif"),
            (6, prior if use_print else f"{snow}-2.tif"),
            (7, f"{snow}-2.tif" if use_print else f"{snow}-3.tif"),
        ]))

    return App(
        name="photos",
        task=(
            "Keep the first scan of each print_id in input order. Read dates in the owner's preferred "
            "order and file under their folder as YYYY/YYYY-MM-DD_lowercase-caption.tif with hyphens "
            "between words. Add -2, -3 and so on before .tif for repeated names."
        ),
        users=users,
        skills=(_ENVELOPE, _PRINT),
        rules=(
            "Use the envelope date for every scan, even if a date is written on the print.",
            "Use the date written on each print when present and the envelope date otherwise.",
        ),
        memory=memory,
        bindings=bindings,
        jobs=tuple(jobs),
    )
