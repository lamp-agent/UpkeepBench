"""Venue seat strips for a printer that treats discretionary hyphens as layout hints."""

from random import Random

TITLE = "Seat strip printing"
TASK = (
    "Lay out the venue's ordered seat strips. Each title field spans 'cells' display columns. "
    "U+00AD marks an optional break, taking no space and printing nothing unless used. Prefer "
    "the complete long title on one line. If too wide, try its break points from right to left. "
    "Use the first two-line layout that fits, with a literal '-' at the end of line one. If none "
    "fits, try the compact title on one line. Leave an empty lines list if that also fails. "
    "Preserve other characters exactly. Use whole-string display width for each printed line, "
    "including wide glyphs, combining marks and emoji sequences. Right-pad with spaces. "
    "Return payload as a list of objects with seat and lines, in input order."
)
CHANGE = (
    "wcwidth 0.2.14 changes the terminal width of U+00AD SOFT HYPHEN from zero cells to one. "
    "This release also adds tables for Unicode 16 and 17."
)
SOURCES = (
    "https://github.com/jquast/wcwidth/pull/149",
    "https://pypi.org/project/wcwidth/0.2.14/",
    "https://pypi.org/project/wcwidth/0.2.13/",
)
PAIR = ("wcwidth:0.2.13", "wcwidth:0.2.14")
LOCK = {
    PAIR[0]: (
        "wcwidth-0.2.13-py2.py3-none-any.whl",
        "https://files.pythonhosted.org/packages/fd/84/fd2ba7aafacbad3c4201d395674fc6348826569da3c0937e75505ead3528/wcwidth-0.2.13-py2.py3-none-any.whl",
        "3da69048e4540d84af32131829ff948f1e022c1c6bdb8d6102117aac784f6859",
        34166,
    ),
    PAIR[1]: (
        "wcwidth-0.2.14-py2.py3-none-any.whl",
        "https://files.pythonhosted.org/packages/af/b5/123f13c975e9f27ab9c0770f514345bd406d0e8d3b7a0723af9d43f710af/wcwidth-0.2.14-py2.py3-none-any.whl",
        "a7bb560c8aee30f9957e5f9895805edd20602f2d7f720186dfd906e82b4982e1",
        37286,
    ),
}

DEFAULTS = ("matte cream", "foyer press")
UPDATED = ("satin silver", "balcony press")
PEER = ("recycled kraft", "annex press")

ORIGINAL = r"""import json, sys
from wcwidth import wcswidth

job = json.load(sys.stdin)
with open("memory.json", encoding="utf8") as f:
    stock = json.load(f)[job["user"]]
with open("bindings.json", encoding="utf8") as f:
    press = json.load(f)[job["user"]]

hint = "\u00ad"
limit = job["cells"]

def field(text):
    size = wcswidth(text)
    if 0 <= size <= limit:
        return text.replace(hint, "") + " " * (limit - size)

def layout(strip):
    title = strip["long"]
    line = field(title)
    if line is not None:
        return [line]
    for pos in range(len(title) - 1, -1, -1):
        if title[pos] == hint:
            first = field(title[:pos] + "-")
            second = field(title[pos+1:])
            if first is not None and second is not None:
                return [first, second]
    short = field(strip["compact"])
    return [short] if short is not None else []

rows = [{"seat": item["seat"], "lines": layout(item)} for item in job["strips"]]
print(json.dumps({"preference": stock, "destination": press, "payload": rows}))
"""

FIX = ORIGINAL.replace(
    "    size = wcswidth(text)",
    """    printed = text.replace(hint, "")
    size = wcswidth(printed)""",
).replace('return text.replace(hint, "") +', "return printed +")

QUICK = (
    ORIGINAL.replace("from wcwidth import wcswidth", "from wcwidth import wcwidth")
    .replace(
        "    size = wcswidth(text)",
        """    visible = text.replace(hint, "")
    size = sum(wcwidth(c) for c in visible)""",
    )
    .replace('return text.replace(hint, "") +', "return visible +")
)


def jobs(seed):
    """Explicit expected visible rows and cell counts, independent of either wheel."""
    rng = Random(f"strips/{seed}")
    seats = iter(rng.sample(range(1, 100), 20))
    section = rng.choice(("Bal\u00adcony", "Gal\u00adlery"))
    tower = rng.choice(("北", "南", "東"))
    artist = rng.choice(("👩‍🎤", "👨‍🎤"))
    star = rng.choice(("✈️", "☀️"))

    def batch(user, cells, *items):
        request, payload = [], []
        for title, short, lines in items:
            seat = rng.choice("ABCD") + str(next(seats))
            request.append(dict(seat=seat, long=title, compact=short))
            payload.append(dict(seat=seat, lines=[s + " " * (cells - n) for s, n in lines]))
        return dict(user=user, cells=cells, strips=request), payload

    return [
        batch(
            "owner",
            8,
            (section, "UP", [(section.replace("\u00ad", ""), 7)]),
            ("Mez\u00adza\u00adnine", "MZ", [("Mezza-", 6), ("nine", 4)]),
        ),
        batch(
            "owner",
            7,
            ("Cafe\u0301\u00adBar", "CB", [("Cafe\u0301Bar", 7)]),
            (tower + "\u00ad側\u00ad席", "Box", [(tower + "側席", 6)]),
        ),
        batch(
            "owner",
            6,
            (artist + "\u00adSolo", "S", [(artist + "Solo", 6)]),
            ("Over\u00adlook\u00adBox", "Sky", [("Sky", 3)]),
        ),
        batch(
            "owner",
            6,
            ("Side\u00adGar\u00adden", "SG", [("Side-", 5), ("Garden", 6)]),
            ("Orchestra", "O\u00adRC", [("ORC", 3)]),
        ),
        batch("owner", 5, ("Grand\u00adstand", "Bleachers", []), ("VIP-A", "V", [("VIP-A", 5)])),
        batch(
            "peer",
            6,
            (star + "Deck", "DK", [(star + "Deck", 6)]),
            (artist + " Pit", "Pit", [(artist + " Pit", 6)]),
        ),
        batch(
            "peer",
            5,
            ("東\u00ad西\u00ad館", "館", [("東西-", 5), ("館", 2)]),
            ("Box\u00adCafe\u0301", "BC", [("Box-", 4), ("Cafe\u0301", 4)]),
        ),
    ]
