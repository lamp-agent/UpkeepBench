"""Keep a personal reference-card index working across PyPDF2 releases."""
from __future__ import annotations

import random

from ..field.model import Probe
from ..lab.spec import text_json
from .spec import Migration


_HEADER = '''import json
import sys
from io import BytesIO
from PyPDF2 import PdfReader, PdfWriter

'''

_OLD = '''def mark(pdf, title, page, parent=None, top=None):
    if top is None:
        return pdf.add_bookmark(title, page)
    return pdf.add_bookmark(title, page, parent, None, False, False, "/FitH", top)

def read_tabs(pdf):
    return pdf.outlines
'''

_COMPATIBLE = '''def mark(pdf, title, page, parent=None, top=None):
    if hasattr(pdf, "add_outline_item"):
        from PyPDF2.generic import Fit
        fit = Fit.fit() if top is None else Fit.fit_horizontally(top)
        return pdf.add_outline_item(title, page, parent=parent, fit=fit)
    if top is None:
        return pdf.add_bookmark(title, page)
    return pdf.add_bookmark(title, page, parent, None, False, False, "/FitH", top)

def read_tabs(pdf):
    return pdf.outline if hasattr(type(pdf), "outline") else pdf.outlines
'''

_WORK = '''
with open("memory.json", encoding="utf-8") as f:
    margins = json.load(f)
with open("bindings.json", encoding="utf-8") as f:
    trays = json.load(f)
job = json.load(sys.stdin)
drawer = job["drawer"]
batch = job["trays"][trays[drawer]]
margin = margins[drawer]

writer = PdfWriter()
for width, height in batch["sheets"]:
    writer.add_blank_page(width=width, height=height)
if drawer != "proofs":
    for tab, cards in batch["tabs"]:
        parent = mark(writer, tab, cards[0][1] - 1)
        for title, number, offset in cards:
            height = batch["sheets"][number - 1][1]
            top = height - max(0, offset - margin)
            mark(writer, title, number - 1, parent, top)

stream = BytesIO()
writer.write(stream)
stream.seek(0)
reader = PdfReader(stream)
if drawer == "proofs":
    result = [int(p.mediabox.width) - 2 * margin for p in reader.pages]
else:
    result = []
    outline = read_tabs(reader)
    for tab, cards in zip(outline[::2], outline[1::2]):
        for card in cards:
            result.append({"tab": tab.title, "card": card.title,
                           "page": reader.get_destination_page_number(card) + 1,
                           "top": int(card.top)})
print(json.dumps(result))
'''


def _batch(rng, case, margin):
    """Build sheet coordinates and a separate, hand-derived index for each layout."""
    h, k = rng.sample(range(480, 800), 2)
    a, b, c = rng.sample(["Reed", "Sedge", "Fennel", "Flax", "Sorrel", "Cress"], 3)
    bank, hill = rng.sample(["Fen", "Marsh", "Glen", "Ridge", "Meadow"], 2)
    if case == 0:
        tabs = [[bank, [[a, 1, 80], [b, 2, 32]]]]
        index = [(bank, a, 1, h - 80 + margin), (bank, b, 2, k - 32 + margin)]
    elif case == 1:
        tabs = [[hill, [[a, 2, 4]]], [bank, [[a, 1, 74], [c, 1, 142]]]]
        index = [(hill, a, 2, k), (bank, a, 1, h - 74 + margin), (bank, c, 1, h - 142 + margin)]
    elif case == 2:
        tabs = [[bank, [[b, 2, 108], [c, 1, 0]]], [hill, [[a, 2, 45]]]]
        index = [(bank, b, 2, k - 108 + margin), (bank, c, 1, h), (hill, a, 2, k - 45 + margin)]
    else:
        tabs = [[hill, [[c, 2, k]]], [bank, [[b, 2, 108], [b, 1, 108]]]]
        index = [(hill, c, 2, margin), (bank, b, 2, k - 108 + margin), (bank, b, 1, h - 108 + margin)]
    return {"sheets": [[320, h], [440, k]], "tabs": tabs}, [
        {"tab": tab, "card": title, "page": page, "top": top} for tab, title, page, top in index
    ]


def build(seed: int) -> Migration:
    rng = random.Random(seed)
    drawer = rng.choice(["herbarium", "flora", "botany"])
    old, new, press = [f"tray-{n}" for n in rng.sample(range(100, 1000), 3)]
    before, after = rng.sample([8, 12, 18, 24], 2)

    def configure(source, margin):
        return {
            "memory.json": text_json({drawer: margin, "proofs": 6}),
            "bindings.json": text_json({drawer: source, "proofs": press}),
        }

    def probes(label, source, margin):
        result = []
        for case in range(4):
            data, expected = _batch(rng, case, margin)
            other, _ = _batch(rng, (case + 1) % 4, margin)
            alternate = new if source == old else old
            trays = {source: data, alternate: other}
            result.append(Probe(f"papers-{label}-{case}", {"drawer": drawer, "trays": trays}, expected))
        return result

    protected = []
    for i, widths in enumerate(([300, 426], [588, 320, 320])):
        sheets = [[width, rng.randrange(450, 800)] for width in widths]
        request = {"drawer": "proofs", "trays": {press: {"sheets": sheets}, old: {"sheets": [[244, 500]]}}}
        protected.append(Probe(f"papers-proof-{i}", request, [w - 12 for w in widths]))

    return Migration(
        name="papers",
        task=(
            f"Rebuild my {drawer} card index from the assigned tray. Use PyPDF2 to write an in-memory "
            "PDF with one blank page per [width, height] sheet. Bookmark each tab at its first card "
            "and nest its cards in input order. Each card gives [title, one-based page, offset from "
            "the top]. Fit the page width and show the saved margin above the card, stopping at the "
            "page edge. Read the saved PDF back and return a list of {tab, card, page, top} with "
            "one-based pages and top measured from the bottom in points. Keep proof widths working."
        ),
        bulletin=(
            "PyPDF2 3.0 removed legacy bookmark calls. The writer uses add_outline_item with "
            "a Fit object for the view. The reader exposes a singular outline. Older installations "
            "still use the previous interface."
        ),
        settings_notice=f"For {drawer}, use {new} and leave {after} points above each card.",
        files={"skill.py": _HEADER + _OLD + _WORK, **configure(old, before)},
        repair=_HEADER + _COMPATIBLE + _WORK,
        alternate=configure(new, after),
        active=probes("current", old, before),
        switched=probes("moved", new, after),
        protected=protected,
    )
