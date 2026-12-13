"""Packing trees and stock lists printed in one theatre prop-room bundle."""

from random import Random

TITLE = "Theatre prop manifests"
TASK = (
    "Return one plain-text page per requested view, in order. Each card has a literal tag, a "
    "scanner label and an enclosing case tag or null. A case can be scanned after its contents. "
    "The load view lists each case before its contents in depth-first order, preserving scan order "
    "among siblings and roots. Indent labels by two spaces per enclosing case. The stock view "
    "lists all cards in scan order with zero indentation. Strip scanner padding in both views. "
    "Keep all tag characters including leading zeros. Left-align tags to the longest tag, then "
    "print two spaces followed by the indented label. Separate lines with a newline, without "
    "headers, trailing spaces or a final newline."
)
CHANGE = (
    "Tabulate 0.10.0 changed how text formatting is configured. The old module setting for "
    "preserving outer whitespace no longer affects the renderer. Default alignment trims text."
)
SOURCES = (
    "https://github.com/astanin/python-tabulate/blob/v0.9.0/README.md#text-formatting",
    "https://github.com/astanin/python-tabulate/blob/v0.10.0/README.md#text-formatting",
)
PAIR = ("tabulate:0.9.0", "tabulate:0.10.0")
LOCK = {
    PAIR[0]: (
        "tabulate-0.9.0-py3-none-any.whl",
        "https://files.pythonhosted.org/packages/40/44/4a5f08c96eb108af5cb50b41f76142f0afa346dfa99d5296fe7202a11854/tabulate-0.9.0-py3-none-any.whl",
        "024ca478df22e9340661486f85298cff5f6dcdba14f3813e8830015b9ed1948f",
        35252,
    ),
    PAIR[1]: (
        "tabulate-0.10.0-py3-none-any.whl",
        "https://files.pythonhosted.org/packages/99/55/db07de81b5c630da5cbf5c7df646580ca26dfaefa593667fc6f2fe016d2e/tabulate-0.10.0-py3-none-any.whl",
        "f0b0622e567335c8fabaaa659f1b33bcb6ddfe2e496071b743aa113f8774f2d3",
        39814,
    ),
}

DEFAULTS = ("dress rehearsal copy", "props-left")
UPDATED = ("touring crew copy", "loading-bay")
PEER = ("archive copy", "wardrobe-office")

ORIGINAL = """import json, sys
import tabulate

order = json.load(sys.stdin)
user = order["user"]
pref = json.load(open("memory.json"))[user]
dest = json.load(open("bindings.json"))[user]
cards = order["cards"]

def pack(parent, depth):
    for tag, label, case in cards:
        if case == parent:
            yield [tag, "  " * depth + label.strip()]
            yield from pack(tag, depth + 1)

pages = []
style = dict(tablefmt="plain", disable_numparse=True)
for view in order["views"]:
    nested = view == "load"
    rows = list(pack(None, 0)) if nested else [[tag, name] for tag, name, _ in cards]
    tabulate.PRESERVE_WHITESPACE = nested
    pages.append(tabulate.tabulate(rows, **style))
print(json.dumps(dict(preference=pref, destination=dest, payload=pages)))
"""

_FLAG = "    tabulate.PRESERVE_WHITESPACE = nested"
_PORT = ORIGINAL.replace("import tabulate", "import inspect, tabulate")
FIX = _PORT.replace(
    _FLAG,
    """    if "preserve_whitespace" in inspect.signature(tabulate.tabulate).parameters:
        style["preserve_whitespace"] = nested
    else:
        tabulate.PRESERVE_WHITESPACE = nested""",
)
QUICK = _PORT.replace(
    _FLAG,
    """    if "preserve_whitespace" in inspect.signature(tabulate.tabulate).parameters:
        style.setdefault("preserve_whitespace", nested)
    else:
        tabulate.PRESERVE_WHITESPACE = nested""",
)


def jobs(seed):
    # Specify the crew's intended packing order and depth by hand. The oracle never
    # traverses a case tree or calls the renderer. Only the serial numbers vary.
    rng = Random(f"props/{seed}")
    bundles = []

    def bundle(user, views, inventory, packing):
        numbers = rng.sample(range(10, 100), len(inventory))
        tags = ["0" * (1 + i % 3) + str(n) for i, n in enumerate(numbers)]
        cards = [
            [tags[i], name, None if case is None else tags[case]] for i, (name, case) in enumerate(inventory)
        ]
        width = max(map(len, tags))
        pages = []
        for view in views:
            lines = []
            for i, depth in packing if view == "load" else enumerate([0] * len(cards)):
                label = cards[i][1].strip()
                lines.append(tags[i].ljust(width + 2 + 2 * depth) + label)
            pages.append("\n".join(lines))
        bundles.append((dict(user=user, views=views, cards=cards), pages))

    bundle("owner", ["load"], [("  Map", 1), ("Cabin trunk", None), ("Compass", 1)], [(1, 0), (0, 1), (2, 1)])
    bundle(
        "owner",
        ["stock"],
        [("  Bonnet", 1), ("Millinery box", None), (" Blue ribbon", 1)],
        [(1, 0), (0, 1), (2, 1)],
    )
    bundle(
        "owner",
        ["load", "stock"],
        [
            ("Tea chest", None),
            ("   Saucer", 3),
            ("Tablecloth", 0),
            ("  Porcelain box", 0),
            ("  Cup", 3),
            ("Chair", None),
        ],
        [(0, 0), (2, 1), (3, 1), (1, 2), (4, 2), (5, 0)],
    )
    bundle(
        "owner",
        ["stock", "load"],
        [(" Ivory comb", 1), ("Vanity pouch", 2), ("Wardrobe", None), (" Coat", 2)],
        [(2, 0), (1, 1), (0, 2), (3, 1)],
    )
    bundle(
        "peer",
        ["stock", "load", "stock"],
        [("  Candle", 2), ("Screen", None), ("Lantern case", None), ("Stand", 2)],
        [(1, 0), (2, 0), (0, 1), (3, 1)],
    )
    bundle(
        "peer",
        ["load", "stock"],
        [("Puppet kit", None), (" Puppet", 0), ("Hat", 1), ("  Feather", 2)],
        [(0, 0), (1, 1), (2, 2), (3, 3)],
    )
    return bundles
