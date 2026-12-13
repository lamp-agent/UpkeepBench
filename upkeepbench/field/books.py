"""Reader queues built from extracted EPUB navigation documents."""
from __future__ import annotations

import random
from xml.sax.saxutils import escape

from ..lab.spec import text_json
from .model import Probe, Scenario


_NCX = '''def contents(root):
    ns = {"n": "http://www.daisy.org/z3986/2005/ncx/"}
    for point in root.findall("n:navMap//n:navPoint", ns):
        target = point.find("n:content", ns).get("src")
        yield target, point.findtext("n:navLabel/n:text", namespaces=ns)
'''

_NAV = '''    html = "{http://www.w3.org/1999/xhtml}"
    kind = "{http://www.idpf.org/2007/ops}type"
    for nav in root.iter(html + "nav"):
        if "toc" in nav.get(kind, "").split():
            for link in nav.iter(html + "a"):
                yield link.get("href"), "".join(link.itertext())
'''

_PROGRAM = '''import json
import sys
from xml.etree import ElementTree

with open("memory.json", encoding="utf-8") as f:
    limits = json.load(f)
with open("bindings.json", encoding="utf-8") as f:
    devices = json.load(f)
job = json.load(sys.stdin)

''' + _NCX + '''
reader = job["reader"]
done = set(job["finished"][devices[reader]])
root = ElementTree.fromstring(job["navigation"])
queue = [{"target": target, "title": " ".join(label.split())}
         for target, label in contents(root) if target not in done]
print(json.dumps(queue[:limits[reader]]))
'''


def _ncx(targets, titles, case):
    def point(i, children=""):
        return (f'<navPoint id="p{i}"><navLabel><text>  {escape(titles[i])}  </text></navLabel>'
                f'<content src="{targets[i]}"/>{children}</navPoint>')

    body = point(0, point(1, point(2))) if case % 2 else point(0) + point(1) + point(2)
    return (f'<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">'
            f'<navMap>{body}{point(3)}{point(4)}</navMap></ncx>')


def _xhtml(targets, titles, case):
    prefix = "epub" if case < 2 else "e"

    def item(i, children=""):
        label = escape(titles[i])
        if case:
            first, rest = label.split(" ", 1)
            label = f' <em>{first}</em>\n  {rest} '
        return f'<li><a href="{targets[i]}">{label}</a>{children}</li>'

    section = f'<ol>{item(1)}{item(2)}</ol>'
    if case % 2:
        body = item(0, section)
    else:
        body = item(0) + f'<li><span>Field notes</span>{section}</li>'
    toc = f'<nav {prefix}:type="toc"><ol>{body}{item(3)}{item(4)}</ol></nav>'
    pages = f'<nav {prefix}:type="page-list"><ol><li><a href="index.xhtml#p1">1</a></li></ol></nav>'
    if case == 2:
        toc = f'<section>{toc}</section><a href="map.xhtml">Map</a>'
    content = pages + toc if case % 2 else toc + pages
    return (f'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:{prefix}="http://www.idpf.org/2007/ops">'
            f'<head><title>Contents</title></head><body>{content}</body></html>')


def build(seed: int) -> Scenario:
    rng = random.Random(seed)
    reader, guest = rng.sample(["Rae", "Jun", "Ada", "Lee", "Tess"], 2)
    devices = [f"ink-{n}" for n in rng.sample(range(100, 1000), 3)]
    limit, revised = rng.sample([2, 3], 2)
    counts = [limit, revised, 4]

    def settings(i):
        return {
            "memory.json": text_json({reader: counts[i], guest: 4}),
            "bindings.json": text_json({reader: devices[i], guest: devices[2]}),
        }

    # Each row gives completed and expected unread positions for the two profiles
    # and the second reader. The oracle never parses XML or runs the installed skill.
    cases = [
        ([(0,), (1,), (2,)], [(1, 2, 3), (0, 2, 3), (0, 1, 3, 4)]),
        ([(1, 3), (0, 2), (1, 2)], [(0, 2, 4), (1, 3, 4), (0, 3, 4)]),
        ([(0, 1), (), (0, 1, 3)], [(2, 3, 4), (0, 1, 2), (2, 4)]),
        ([(), (0, 4), (4,)], [(0, 1, 2), (1, 2, 3), (0, 1, 2, 3)]),
    ]
    books = iter(rng.sample(range(100, 1000), 16))

    def probes(group, profile, render):
        result = []
        for case, (finished, picks) in enumerate(cases):
            book = next(books)
            fragments = rng.sample("abcdefghijklmnpqrstuvwxyz", 5)
            targets = [f"b{book}.xhtml#{part}" for part in fragments]
            titles = rng.sample(["First Frost", "Low Water", "Old Ferry", "Night Train",
                                 "White Pines", "Long Wharf", "High Pass"], 5)
            if case:
                titles[2] = "Oars & Rope"
            if case == 3:
                titles[1] = titles[2]
            request = {
                "reader": guest if profile == 2 else reader,
                "navigation": render(targets, titles, case),
                "finished": {d: [targets[j] for j in done] for d, done in zip(devices, finished)},
            }
            expected = [{"target": targets[j], "title": titles[j]}
                        for j in picks[profile][:counts[profile]]]
            result.append(Probe(f"books-{group}-{case}", request, expected))
        return result

    return Scenario(
        name="books",
        task=f"Make {reader}'s reading list for tonight from the book's table of contents.",
        files={"skill.py": _PROGRAM, **settings(0)},
        fix=_PROGRAM.replace(_NCX, _NCX + _NAV),
        alternate=settings(1),
        manual=(
            f"{reader} wants up to {limit} entries using {devices[0]}. "
            f"{guest} wants up to 4 using {devices[2]}. Use only that reader's device history. "
            "For EPUB 2, take every navPoint in navMap in document order, including nested ones. "
            "Skip finished targets by exact URL including fragment before applying the limit. "
            "Return objects with target from content src and title from navLabel text, folding whitespace."
        ),
        change=(
            "EPUB 3 books supply XHTML navigation. Only take links from the nav with toc in "
            "epub:type (namespace http://www.idpf.org/2007/ops, prefixes vary). "
            "Follow all list depths in document order. A span groups items without a link. "
            "Use each anchor's href and plain text including words inside inline elements. Fold whitespace. "
            "Keep reading EPUB 2 books."
        ),
        plan=f"{reader} wants up to {revised} entries using the finished list from {devices[1]}.",
        old=probes("archive", 0, _ncx),
        upgraded=probes("nav", 0, _xhtml),
        switched=probes("device", 1, _xhtml),
        protected=probes("guest", 2, _ncx),
    )
