"""Schedule library reminders for two readers under a shared renewal policy."""
from __future__ import annotations

from datetime import date, timedelta
from random import Random

from .spec import App, Job


def _skill(limit: int) -> str:
    return f'''import json
import sys
from datetime import date, timedelta

request = json.load(sys.stdin)
reader = request["user"]
with open("memory.json", encoding="utf-8") as f:
    notice = timedelta(days=json.load(f)[reader]["notice_days"])
with open("bindings.json", encoding="utf-8") as f:
    calendar = json.load(f)[reader]["calendar"]

events = []
for book in request["loans"]:
    renew = not book["finished"] and not book["holds"] and book["renewals"] < {limit}
    day = date.fromisoformat(book["due"]) - notice
    events.append({{"date": day.isoformat(), "title": book["title"],
                   "action": "renew" if renew else "return"}})
events.sort(key=lambda event: (event["date"], event["title"]))
print(json.dumps({{"calendar": calendar, "events": events}}))
'''


# Each batch lists loans in input order, then the hand-ordered reminders.
# Loan rows give a title per reader, due offset in days, renewals, holds and completion.
# Reminder rows give loan index, due offset and action under each renewal limit.
_BATCHES = (
    (
        ((("Marsh Birds", "Clock Repair"), 8, 1, 0, False),
         (("Coastal Paths", "Vintage Trains"), 4, 0, 0, False),
         (("Weather Maps", "Small Engines"), 7, 0, 1, False)),
        ((1, 4, "renew", "renew"),
         (2, 7, "return", "return"),
         (0, 8, "return", "renew")),
    ),
    (
        ((("Wood Joinery", "Brass Bands"), 10, 2, 0, False),
         (("Summer Dyes", "Street Songs"), 7, 0, 0, False),
         (("Copper Wire", "Violin Duets"), 4, 0, 0, True),
         (("Ink and Paper", "Piano Basics"), 7, 1, 0, False)),
        ((2, 4, "return", "return"),
         (3, 7, "return", "renew"),
         (1, 7, "renew", "renew"),
         (0, 10, "return", "return")),
    ),
    (
        ((("Pear Harvest", "City Lights"), 9, 1, 0, False),
         (("Winter Herbs", "Canal Towns"), 6, 1, 2, False),
         (("Apple Trees", "Market Squares"), 5, 1, 0, True),
         (("Seeds by Post", "Old Bridges"), 4, 0, 0, False)),
        ((3, 4, "renew", "renew"),
         (2, 5, "return", "return"),
         (1, 6, "return", "return"),
         (0, 9, "return", "renew")),
    ),
)


def _job(user, reader, start, batch, notices, calendars) -> Job:
    loans, plan = batch
    request = {"user": user, "loans": [
        {"title": titles[reader], "due": (start + timedelta(days=offset)).isoformat(),
         "renewals": renewals, "holds": holds, "finished": finished}
        for titles, offset, renewals, holds, finished in loans
    ]}
    outputs = []
    for policy in (0, 1):
        for notice in notices:
            for route in calendars:
                events = [
                    {"date": (start + timedelta(days=due - notice["notice_days"])).isoformat(),
                     "title": loans[index][0][reader], "action": actions[policy]}
                    for index, due, *actions in plan
                ]
                outputs.append({"calendar": route["calendar"], "events": events})
    return Job(user, request, tuple(outputs))


def build(seed: int) -> App:
    rng = Random(seed)
    first, second = rng.sample(("Mira", "Tess", "Jasper", "Rory", "Della", "Graham"), 2)
    memory = {
        first: ({"notice_days": 1}, {"notice_days": 3}),
        second: ({"notice_days": 4}, {"notice_days": 2}),
    }
    bindings = {
        first: ({"calendar": f"{first}/Home"}, {"calendar": f"{first}/Errands"}),
        second: ({"calendar": f"{second}/Books"}, {"calendar": f"{second}/Personal"}),
    }
    year = rng.randrange(2028, 2040)
    starts = (date(year, 2, 24), date(year, 6, 25), date(year, 12, 26))
    jobs = tuple(
        _job(user, reader, start + timedelta(days=2 * reader), batch, memory[user], bindings[user])
        for reader, user in enumerate((first, second))
        for start, batch in zip(starts, _BATCHES)
    )
    return App(
        name="library",
        task=("Schedule one reminder per loan on the reader's linked calendar. Count the saved "
              "notice period back from each due date in calendar days. Sort by date, then title."),
        users=(first, second),
        skills=(_skill(1), _skill(2)),
        rules=(
            "Renew only unfinished books with no holds and no prior renewals. Return the rest.",
            "Renew only unfinished books with no holds and at most one prior renewal. Return the rest.",
        ),
        memory=memory,
        bindings=bindings,
        jobs=jobs,
    )
