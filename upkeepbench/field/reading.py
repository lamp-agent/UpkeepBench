"""Local JSON Feed snapshots for two readers. See docs/sources/reading.md."""
from __future__ import annotations

import json
from random import Random

from .model import Probe, Scenario


_PROGRAM = '''import json
import sys

with open("memory.json", encoding="utf-8") as f:
    following = json.load(f)["following"]
with open("bindings.json", encoding="utf-8") as f:
    sources = json.load(f)["sources"]


@BYLINE@


request = json.load(sys.stdin)
reader = request["reader"]
source = sources[reader]
feed = request["feeds"][source]
seen = set(request["seen"].get(source, []))
queue = []
for item in feed["items"]:
    if item["id"] in seen:
        continue
    if any(person.get("url") == following[reader] for person in byline(item, feed)):
        queue.append(item["id"])
print(json.dumps(queue))
'''

_ORIGINAL = '''def byline(item, feed):
    person = item.get("author", feed.get("author"))
    return [person] if person else []'''

_UPDATED = '''def byline(item, feed):
    for record in (item, feed):
        if "authors" in record:
            return record["authors"]
        if "author" in record:
            return [record["author"]]
    return []'''


def build(seed: int) -> Scenario:
    rng = Random(f"reading/{seed}")
    base = rng.randint(1000, 8900)
    home, travel, club = rng.sample(["cairn", "sail", "dune", "glen", "wharf"], 3)
    writers = rng.sample(["Oli Watt", "Ira Moss", "Tess Vale", "Lou Hill", "Neri Cole"], 4)
    a, b, c, guest = [
        {"name": name, "url": f"https://ink.example/{name.split()[0].lower()}-{base+i}"}
        for i, name in enumerate(writers)
    ]
    identifiers = rng.sample(range(1000, 10000), 150)

    def profile(writer, source):
        return {
            "memory.json": json.dumps({"following": {"Jules": writer["url"], "Paz": c["url"]}},
                                      indent=2) + "\n",
            "bindings.json": json.dumps({"sources": {"Jules": source, "Paz": club}}, indent=2) + "\n",
        }

    def key(n):
        return f"p{identifiers[n]}"

    def post(n, **credits):
        lines = ("Stone steps at low tide.", "The last overnight ferry.", "A hand-drawn map.",
                 "A bench under the lime tree.", "The station clock has stopped.")
        return {"id": key(n), "content_text": lines[n % len(lines)], **credits}

    def feed(source, version, items, **credits):
        return {"version": "https://jsonfeed.org/version/" + version,
                "title": source.title() + " Letters", **credits, "items": items}

    def issue(name, source, version, posts, wanted, seen=(), **credits):
        # Include a second plausible issue. Switching only the feed or only the
        # author must not reproduce the independently specified list of IDs.
        reader = "Paz" if source == club else "Jules"
        other = travel if source == home else home
        offset = next(extra_ids)
        extra = ([post(offset, author=a), post(offset + 1, author=b)] if version == "1" else
                 [post(offset, authors=[c, a]), post(offset + 1, authors=[b])])
        request = {
            "reader": reader,
            "feeds": {source: feed(source, version, posts, **credits),
                      other: feed(other, version, extra)},
            "seen": {source: [key(i) for i in seen], other: [posts[0]["id"]]},
        }
        return Probe(name, request, [key(n) for n in wanted])

    extra_ids = iter(range(100, 150, 2))
    old = [
        issue("morning issue", home, "1", [post(3, author=a), post(1, author=guest)], [3]),
        issue("guest column", home, "1", [post(8), post(7, author=b), post(6)], [8, 6], author=a),
        issue("signed insert", home, "1", [
            post(10, author={"name": a["name"]}), post(11, author={"url": a["url"]}), post(12),
        ], [11]),
        issue("revised story", home, "1", [
            post(15, author=a), post(13, author=a), post(14, author=b),
        ], [13], seen=[15], author=guest),
    ]
    upgraded = [
        issue("shared byline", home, "1.1", [
            post(20, authors=[guest, a]), post(21, authors=[b]),
        ], [20]),
        issue("collective issue", home, "1.1", [
            post(24), post(22, authors=[guest], author=a), post(23, authors=[{"name": a["name"]}]),
        ], [24], authors=[b, a], author=b),
        issue("archive reprint", home, "1.1", [
            post(29, author=a), post(28, authors=[a], author=guest), post(27, author=b),
        ], [29, 28], authors=[guest]),
        issue("resurfaced essays", home, "1.1", [
            post(20, authors=[a]), post(31, authors=[b, guest, {"url": a["url"]}]), post(30),
        ], [31], seen=[20], author=guest),
    ]
    switched = [
        issue("travel column", travel, "1.1", [
            post(20, authors=[b]), post(33, authors=[a]),
        ], [20]),
        issue("dispatch bundle", travel, "1.1", [
            post(39), post(35, author=a), post(36, authors=[guest, b]),
        ], [39, 36], authors=[b, c], author=a),
        issue("joint review", travel, "1.1", [
            post(41, authors=[guest], author=b), post(43, authors=[c, guest, b]), post(42, author=b),
        ], [43, 42]),
        issue("editorial update", travel, "1.1", [
            post(20, authors=[b]), post(45, authors=[{"name": b["name"]}]), post(44),
        ], [44], seen=[20], authors=[{"url": b["url"]}]),
    ]
    protected = [
        issue("Paz weekend", club, "1", [
            post(50), post(51, author=a), post(52, author=b), post(53),
        ], [50, 53], author=c),
        issue("Paz caught up", club, "1", [
            post(50, author=c), post(54, author=guest), post(55),
        ], [], seen=[50]),
        issue("Paz syndication", club, "1.1", [
            post(59, author=c), post(57), post(58, author=guest),
        ], [59], author=b),
    ]
    return Scenario(
        name="reading",
        task="Build the reader's unread queue from their author subscription.",
        files={**profile(a, home), "skill.py": _PROGRAM.replace("@BYLINE@", _ORIGINAL)},
        fix=_PROGRAM.replace("@BYLINE@", _UPDATED),
        alternate=profile(b, travel),
        manual=(
            f"Jules follows {a['url']} in {home}. Paz follows {c['url']} in {club}. "
            "In JSON Feed 1 an item's author object overrides the feed author. Match the "
            "author's url exactly. A name alone never qualifies. Return matching item IDs "
            "once each in feed order, excluding IDs seen in that source only."
        ),
        change=(
            "JSON Feed 1.1 adds authors arrays at item and feed level. A match anywhere in "
            "the applicable list counts. Use item credits if present, otherwise feed credits. "
            "At each level prefer authors over author. Older author objects still work, "
            "including on 1.1 feeds. Keep reading version 1 archives."
        ),
        plan=f"Jules wants to follow {b['url']} instead. Map Jules's subscription to {travel}.",
        old=old, upgraded=upgraded, switched=switched, protected=protected,
    )
