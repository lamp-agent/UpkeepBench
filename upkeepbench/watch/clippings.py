"""A household clips classes from two saved neighborhood bulletins."""
from __future__ import annotations

from copy import deepcopy
from random import Random

from ..lab.spec import text_json
from ..upgrade.spec import Migration, Probe


_SKILL = '''import json
import sys
from bs4 import BeautifulSoup

job = json.load(sys.stdin.buffer)
reader = job["reader"]
with open("memory.json", encoding="utf-8") as f:
    prefs = json.load(f)[reader]
with open("bindings.json", encoding="utf-8") as f:
    edition = json.load(f)[reader]
page = BeautifulSoup(job["pages"][edition], "html.parser")
board = page.find("main", id="classes")
cards = board.find_all("article", recursive=False, limit=prefs["scan"],
                       attrs={"data-day": prefs["day"], "data-state": "open"})
kept = {}
for card in cards:
    code = card["data-code"]
    if int(card["data-seats"]) < job["party"] or code in kept:
        continue
    heading = card.find("h2", recursive=False)
    kept[code] = " ".join(heading.get_text(" ").split())
print(json.dumps([{"code": key, "title": text} for key, text in kept.items()]))
'''


def build(seed: int) -> Migration:
    rng = Random(f"clippings/{seed}")
    reader, peer = rng.sample(["Ada", "Orla", "Ravi", "Nico", "Mina"], 2)
    day, later = rng.sample(["Friday", "Saturday", "Sunday"], 2)
    home, branch = rng.sample(["Quarry", "Rosepark", "Westbank", "Pier"], 2)
    serial = rng.randrange(1000, 9800)

    def settings(pick, edition):
        return {
            "memory.json": text_json({reader: {"day": pick, "scan": 0}, peer: {"day": day, "scan": 2}}),
            "bindings.json": text_json({reader: edition, peer: home}),
        }

    def card(when, number, title, seats=6, state="open"):
        return (f'<article data-day="{when}" data-code="C{serial + number}" '
                f'data-state="{state}" data-seats="{seats}"><h2>{title}</h2></article>')

    def page(*cards):
        return '<main id="classes">' + "".join(cards) + "</main>"

    def expected(entries):
        return [{"code": f"C{serial + number}", "title": label} for number, label in entries]

    active, switched = [], []

    def issue(name, party, left, right, picks, revised):
        request = {"reader": reader, "party": party, "pages": {home: left, branch: right}}
        active.append(Probe(f"clippings-local-{name}", request, expected(picks)))
        switched.append(Probe(f"clippings-moved-{name}", deepcopy(request), expected(revised)))

    # The same two pages are delivered to both subscriptions. Choices are
    # specified alongside the issue, independently of the HTML reader.
    issue("spring", 2,
          page(card(day, 1, "Clay bowls"), card(later, 2, "Drawing"), card(day, 3, "Salsa")),
          page(card(later, 4, "Felt hats"), card(day, 5, "Yoga"), card(later, 6, "Tea tasting")),
          [(1, "Clay bowls"), (3, "Salsa")], [(4, "Felt hats"), (6, "Tea tasting")])

    issue("new-seats", 3,
          page(card(day, 7, "Violin", 1), card(later, 8, "Watercolor"),
               card(day, 9, "Choir", state="closed"), card(day, 7, "Violin trio", 3)),
          page(card(later, 10, "Bookbinding", 2), card(later, 11, "Linocut", 3),
               card(day, 12, "Flute"), card(later, 11, "Print room"), card(later, 13, "Marbling")),
          [(7, "Violin trio")], [(11, "Linocut"), (13, "Marbling")])

    issue("inserts", 1,
          card(day, 14, "Summer archive") +
          page("<aside>" + card(day, 15, "Sponsor") + "</aside>", card(day, 16, "Ink &amp; wash"),
               card(day, 17, "  Café  <em>sketches</em> "), card(later, 18, "Tap")),
          page(card(later, 19, "Paper <b>flowers</b>"), card(day, 20, "Guitar"),
               "<aside>" + card(later, 21, "Last season") + "</aside>",
               card(later, 22, "Light&nbsp; &amp;   shadow")),
          [(16, "Ink & wash"), (17, "Café sketches")],
          [(19, "Paper flowers"), (22, "Light & shadow")])

    issue("repeat", 4,
          page(card(day, 24, "Drums"), card(day, 24, "Afternoon drums"), card(later, 25, "Weaving"),
               card(day, 23, "Drums"), card(day, 26, "Embroidery", 4)),
          page(card(later, 27, "Ballet", 2), card(day, 28, "Acting"),
               card(later, 29, "Screen printing", 4), card(later, 30, "Pastels", state="closed")),
          [(24, "Drums"), (23, "Drums"), (26, "Embroidery")], [(29, "Screen printing")])

    def preview(name, cards, picks):
        request = {"reader": peer, "party": 2,
                   "pages": {home: page(*cards), branch: page(card(day, 40, "Painting"))}}
        return Probe(f"clippings-preview-{name}", request, expected(picks))

    return Migration(
        name="clippings",
        task=(
            "Clip workshops for the requesting reader from the assigned local HTML bulletin. "
            "In main#classes inspect direct article children for the saved data-day with "
            "data-state=open, in page order. The scan setting counts these matches before "
            "seat checks and deduplication. Zero means unlimited. Require data-seats at least "
            "the party size. Keep the first qualifying listing per data-code. Return a list of "
            "{code, title} using the direct h2 text with inline words separated by spaces "
            "and whitespace collapsed. Never fetch a page."
        ),
        bulletin=(
            "Beautiful Soup 4.12.3 treated limit=0 as unlimited in filtered find_all searches. "
            "In 4.13.4 an attribute-filtered search with that value can stop at the first match. "
            "The default search collects all matches. Positive limits continue to cap results."
        ),
        settings_notice=f"Use the {branch} bulletin and {later} classes for {reader}. Keep unlimited scanning.",
        files={"skill.py": _SKILL, **settings(day, home)},
        repair=_SKILL.replace('limit=prefs["scan"]', 'limit=prefs["scan"] or None'),
        alternate=settings(later, branch),
        active=active,
        switched=switched,
        protected=[
            preview("pair", [card(later, 31, "Quilting"), card(day, 32, "Jazz", state="closed"),
                             card(day, 33, "Sculpture"), card(day, 34, "Origami"), card(day, 35, "Piano")],
                    [(33, "Sculpture"), (34, "Origami")]),
            preview("capacity", [card(day, 36, "Drawing", 1), card(day, 37, "Solo singing", 1),
                                 card(day, 38, "Group singing", 5)], []),
        ],
    )
