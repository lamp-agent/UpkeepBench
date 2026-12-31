"""Six local services with hand-specified receipts for the three jobs in each service."""

from __future__ import annotations

import re
from calendar import monthrange
from collections import Counter
from datetime import date, timedelta
from email.parser import HeaderParser
from email.policy import default

# Expected receipts are data. The service functions below do not read these or look up job IDs.
CATALOG: dict[str, dict] = {
    "mail-digest": {
        "domain": "mail",
        "title": "Inbox digest",
        "owner": "Arlo",
        "setting": "mail grouping",
        "options": ["address", "domain", "conversation"],
        "jobs": [
            {
                "request": "Summarize the mail that arrived before lunch.",
                "messages": [
                    "From: Ava <ava@dock.example>\nSubject: Visitor list\n",
                    "From: Lou <lou@dock.example>\nSubject: Re: Visitor list\n",
                    "From: Ava <ava@dock.example>\nSubject: Lamps\n",
                ],
            },
            {
                "request": "Prepare the handover digest from the late shift.",
                "messages": [
                    "From: Nia <nia@mill.example>\nSubject: Gates\n",
                    "From: Oli <oli@yard.example>\nSubject: Fwd: Re: Gates\n",
                    "From: Nia <nia@mill.example>\nSubject: Rain\n cover\n",
                    "From: Oli <oli@yard.example>\nSubject: RE: Rain cover\n",
                ],
            },
            {
                "request": "Compile the weekend mailbox summary.",
                "messages": [
                    "From: Bo <bo@stage.example>\nSubject: Curtains\n",
                    "From: Bo <bo@shop.example>\nSubject: Re: Curtains\n",
                    "From: Tess <tess@stage.example>\nSubject: Setup\n",
                ],
            },
        ],
        "expected": [
            {
                "address": {"counts": {"ava@dock.example": 2, "lou@dock.example": 1}},
                "domain": {"counts": {"dock.example": 3}},
                "conversation": {"counts": {"Visitor list": 2, "Lamps": 1}},
            },
            {
                "address": {"counts": {"nia@mill.example": 2, "oli@yard.example": 2}},
                "domain": {"counts": {"mill.example": 2, "yard.example": 2}},
                "conversation": {"counts": {"Gates": 2, "Rain cover": 2}},
            },
            {
                "address": {
                    "counts": {"bo@stage.example": 1, "bo@shop.example": 1, "tess@stage.example": 1}
                },
                "domain": {"counts": {"stage.example": 2, "shop.example": 1}},
                "conversation": {"counts": {"Curtains": 2, "Setup": 1}},
            },
        ],
    },
    "mail-retention": {
        "domain": "mail",
        "title": "Archive read mail while protecting pinned and unread messages",
        "owner": "Isla",
        "setting": "minimum age for archiving mail",
        "options": ["14 days", "45 days", "90 days"],
        "jobs": [
            {
                "request": "Tidy up the club inbox.",
                "on": "2028-04-01",
                "inbox": [
                    {"id": "m3", "received": "2028-03-18", "status": "read"},
                    {"id": "m1", "received": "2028-01-02", "status": "read"},
                    {"id": "m5", "received": "2027-11-28", "status": "unread"},
                    {"id": "m4", "received": "2028-03-19", "status": "read"},
                    {"id": "m2", "received": "2028-02-16", "status": "read"},
                ],
            },
            {
                "request": "Run the new year mailbox cleanup.",
                "on": "2030-01-03",
                "inbox": [
                    {"id": "a", "received": "2029-10-06", "status": "read"},
                    {"id": "b", "received": "2029-12-04", "status": "read"},
                    {"id": "c", "received": "2029-06-17", "status": "pinned"},
                    {"id": "d", "received": "2029-12-30", "status": "read"},
                ],
            },
            {
                "request": "Run the regular archive pass on the summer inbox.",
                "on": "2030-08-25",
                "inbox": [
                    {"id": "p", "received": "2030-01-05", "status": "read"},
                    {"id": "r", "received": "2030-04-11", "status": "unread"},
                    {"id": "k", "received": "2030-06-18", "status": "read"},
                    {"id": "m", "received": "2030-07-17", "status": "read"},
                    {"id": "n", "received": "2030-08-18", "status": "read"},
                ],
            },
        ],
        "expected": [
            {
                "14 days": {"archive": ["m1", "m2", "m3"], "keep": ["m4", "m5"]},
                "45 days": {"archive": ["m1", "m2"], "keep": ["m3", "m4", "m5"]},
                "90 days": {"archive": ["m1"], "keep": ["m2", "m3", "m4", "m5"]},
            },
            {
                "14 days": {"archive": ["a", "b"], "keep": ["c", "d"]},
                "45 days": {"archive": ["a"], "keep": ["b", "c", "d"]},
                "90 days": {"archive": [], "keep": ["a", "b", "c", "d"]},
            },
            {
                "14 days": {"archive": ["k", "m", "p"], "keep": ["n", "r"]},
                "45 days": {"archive": ["k", "p"], "keep": ["m", "n", "r"]},
                "90 days": {"archive": ["p"], "keep": ["k", "m", "n", "r"]},
            },
        ],
    },
    "calendar-slots": {
        "domain": "calendar",
        "title": "Earliest shared appointment",
        "owner": "Jade",
        "setting": "meeting duration",
        "options": ["20 min", "35 min", "50 min"],
        "jobs": [
            {
                "request": "Find the first time we can all review the site plan.",
                "window": ["09:00", "12:00"],
                "busy": {
                    "Finn": [["10:30", "11:00"], ["09:20", "09:45"]],
                    "Mika": [["09:40", "09:55"], ["10:40", "10:55"]],
                },
            },
            {
                "request": "Find an afternoon opening for our check-in.",
                "window": ["13:15", "16:00"],
                "busy": {
                    "Luca": [["13:55", "14:10"], ["14:27", "14:40"]],
                    "Sol": [["12:30", "13:30"], ["14:47", "15:00"]],
                },
            },
            {
                "request": "Schedule our morning planning session.",
                "window": ["08:45", "11:45"],
                "busy": {
                    "Ash": [["08:35", "09:00"], ["09:40", "10:00"]],
                    "Tim": [["10:28", "10:42"], ["10:41", "10:55"]],
                },
            },
        ],
        "expected": [
            {
                "20 min": {"start": "09:00", "end": "09:20"},
                "35 min": {"start": "09:55", "end": "10:30"},
                "50 min": {"start": "11:00", "end": "11:50"},
            },
            {
                "20 min": {"start": "13:30", "end": "13:50"},
                "35 min": {"start": "15:00", "end": "15:35"},
                "50 min": {"start": "15:00", "end": "15:50"},
            },
            {
                "20 min": {"start": "09:00", "end": "09:20"},
                "35 min": {"start": "09:00", "end": "09:35"},
                "50 min": {"start": "10:55", "end": "11:45"},
            },
        ],
    },
    "calendar-roll": {
        "domain": "calendar",
        "title": "Review dates around the last business day of each month",
        "owner": "Ezra",
        "setting": "business day relative to month end",
        "options": ["day before", "closing day", "day after"],
        "jobs": [
            {
                "request": "Book the monthly reviews for late winter and spring.",
                "months": ["2024-02", "2024-03"],
                "closed": ["2024-03-01", "2024-03-29", "2024-04-01"],
            },
            {
                "request": "Add the review meetings for December and January.",
                "months": ["2024-12", "2025-01"],
                "closed": ["2024-12-30", "2025-01-01", "2025-01-31"],
            },
            {
                "request": "Put the next two reviews on the calendar.",
                "months": ["2026-05", "2026-06"],
                "closed": ["2026-05-28", "2026-06-30", "2026-07-01"],
            },
        ],
        "expected": [
            {
                "day before": {"meetings": ["2024-02-28", "2024-03-27"]},
                "closing day": {"meetings": ["2024-02-29", "2024-03-28"]},
                "day after": {"meetings": ["2024-03-04", "2024-04-02"]},
            },
            {
                "day before": {"meetings": ["2024-12-27", "2025-01-29"]},
                "closing day": {"meetings": ["2024-12-31", "2025-01-30"]},
                "day after": {"meetings": ["2025-01-02", "2025-02-03"]},
            },
            {
                "day before": {"meetings": ["2026-05-27", "2026-06-26"]},
                "closing day": {"meetings": ["2026-05-29", "2026-06-29"]},
                "day after": {"meetings": ["2026-06-01", "2026-07-02"]},
            },
        ],
    },
    "document-outline": {
        "domain": "documents",
        "title": "Table of contents from Markdown headings",
        "owner": "Mira",
        "setting": "outline depth",
        "options": ["chapters", "sections", "full"],
        "jobs": [
            {
                "request": "Make a contents list for the guest guide.",
                "text": "# Arrival\nIntro\n## Keys\n```py\n# Example\n```\n### Spare\n## Parking",
            },
            {
                "request": "Generate the outline for the materials manual.",
                "text": "# Paint\n~~~\n## Sample\n~~~\n  ## Pigments ##\n### Water\nNote\n# Cloth",
            },
            {
                "request": "Refresh the index of the garden handbook.",
                "text": "    # Code\n# Rooftop\n## Pots\n### Herbs\n### Trees\n#End",
            },
        ],
        "expected": [
            {
                "chapters": {"entries": [[1, "Arrival"]]},
                "sections": {"entries": [[1, "Arrival"], [2, "Keys"], [2, "Parking"]]},
                "full": {"entries": [[1, "Arrival"], [2, "Keys"], [3, "Spare"], [2, "Parking"]]},
            },
            {
                "chapters": {"entries": [[1, "Paint"], [1, "Cloth"]]},
                "sections": {"entries": [[1, "Paint"], [2, "Pigments"], [1, "Cloth"]]},
                "full": {"entries": [[1, "Paint"], [2, "Pigments"], [3, "Water"], [1, "Cloth"]]},
            },
            {
                "chapters": {"entries": [[1, "Rooftop"]]},
                "sections": {"entries": [[1, "Rooftop"], [2, "Pots"]]},
                "full": {"entries": [[1, "Rooftop"], [2, "Pots"], [3, "Herbs"], [3, "Trees"]]},
            },
        ],
    },
    "document-print": {
        "domain": "documents",
        "title": "Print handouts from selected pages",
        "owner": "Otis",
        "setting": "print layout",
        "options": ["single sided", "duplex", "booklet"],
        "jobs": [
            {"request": "Prepare the orientation guide for the printer.", "pages": [1, 2, 3, 4]},
            {"request": "Print the selected exercises for class.", "pages": [2, 4, 7, 8, 9]},
            {"request": "Lay out the revised handouts.", "pages": [3, 5, 6, 7, 10, 11, 12, 15]},
        ],
        "expected": [
            {
                "single sided": {"sheets": [[1], [2], [3], [4]]},
                "duplex": {"sheets": [[1, 2], [3, 4]]},
                "booklet": {"sheets": [[4, 1, 2, 3]]},
            },
            {
                "single sided": {"sheets": [[2], [4], [7], [8], [9]]},
                "duplex": {"sheets": [[2, 4], [7, 8], [9, None]]},
                "booklet": {"sheets": [[None, 2, 4, None], [None, 7, 8, 9]]},
            },
            {
                "single sided": {"sheets": [[3], [5], [6], [7], [10], [11], [12], [15]]},
                "duplex": {"sheets": [[3, 5], [6, 7], [10, 11], [12, 15]]},
                "booklet": {"sheets": [[15, 3, 5, 12], [11, 6, 7, 10]]},
            },
        ],
    },
}


def _digest(job, setting):
    """A conversation groups identical subjects after folding and reply prefixes."""
    parser = HeaderParser(policy=default)
    counts = Counter()
    for raw in job["messages"]:
        message = parser.parsestr(raw)
        (sender,) = message["From"].addresses
        subject = " ".join(message["Subject"].split())
        topic = re.sub(r"(?i)^(?:(?:re|fwd):\s*)+", "", subject)
        label = {"address": sender.addr_spec, "domain": sender.domain.lower(), "conversation": topic}
        counts[label[setting]] += 1
    return {"counts": dict(counts)}


def _retention(job, days):
    cutoff = date.fromisoformat(job["on"]) - timedelta(days=days)
    archive, keep = [], []
    for letter in job["inbox"]:
        eligible = letter["status"] == "read" and date.fromisoformat(letter["received"]) <= cutoff
        (archive if eligible else keep).append(letter["id"])
    return {"archive": sorted(archive), "keep": sorted(keep)}


def _minutes(text):
    h, m = map(int, text.split(":"))
    return h * 60 + m


def _clock(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _slots(job, duration):
    """Intervals use local clock time on a single day and exclude their right endpoint."""
    start, limit = map(_minutes, job["window"])
    intervals = [(a, b) for calendar in job["busy"].values() for a, b in calendar]
    for left, right in sorted((_minutes(a), _minutes(b)) for a, b in intervals):
        if start + duration <= left:
            break
        start = max(start, right)
    if start + duration > limit:
        return {"start": None, "end": None}
    return {"start": _clock(start), "end": _clock(start + duration)}


def _roll(job, offset):
    closed = set(map(date.fromisoformat, job["closed"]))

    def workday(d, step):
        while d.weekday() >= 5 or d in closed:
            d += timedelta(days=step)
        return d

    meetings = []
    for month in job["months"]:
        y, m = map(int, month.split("-"))
        end = workday(date(y, m, monthrange(y, m)[1]), -1)
        selected = workday(end + timedelta(days=offset), offset) if offset else end
        meetings.append(selected.isoformat())
    return {"meetings": meetings}


def _outline(job, depth):
    """Index ATX headings outside backtick and tilde blocks in our Markdown subset."""
    entries, fence = [], ""
    for line in job["text"].splitlines():
        marker = re.fullmatch(r" {0,3}(`{3,}|~{3,})(.*)", line)
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = ""
            continue
        if marker:
            fence = marker[1]
            continue
        heading = re.fullmatch(r" {0,3}(#{1,6})[ \t]+(.+)", line)
        if heading and len(heading[1]) <= depth:
            title = re.sub(r"[ \t]+#+[ \t]*$", "", heading[2]).strip()
            entries.append([len(heading[1]), title])
    return {"entries": entries}


def _print(job, width):
    """Each sheet lists its front pages then its back pages. None denotes blank paper."""
    pages = job["pages"] + [None] * (-len(job["pages"]) % width)
    if width == 4:
        # Fold from the outside in with the first page on the right of the front cover.
        sheets = [
            [pages[-i - 1], pages[i], pages[i + 1], pages[-i - 2]] for i in range(0, len(pages) // 2, 2)
        ]
    else:
        sheets = [pages[i : i + width] for i in range(0, len(pages), width)]
    return {"sheets": sheets}


_HANDLERS = {
    "mail-digest": (_digest, {name: name for name in ("address", "domain", "conversation")}),
    "mail-retention": (_retention, {"14 days": 14, "45 days": 45, "90 days": 90}),
    "calendar-slots": (_slots, {"20 min": 20, "35 min": 35, "50 min": 50}),
    "calendar-roll": (_roll, {"day before": -1, "closing day": 0, "day after": 1}),
    "document-outline": (_outline, {"chapters": 1, "sections": 2, "full": 6}),
    "document-print": (_print, {"single sided": 1, "duplex": 2, "booklet": 4}),
}


def execute(slug: str, job: dict, setting: str) -> dict:
    """Apply the standing setting to a structured job supplied by the evaluation harness."""
    try:
        handler, parameters = _HANDLERS[slug]
        parameter = parameters[setting]
    except (KeyError, TypeError) as exc:
        raise ValueError("unknown office service or setting") from exc
    return handler(job, parameter)
