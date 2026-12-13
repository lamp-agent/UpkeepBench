"""Additional theatre and pantry orders with hand-specified packing and pickup plans."""

from copy import deepcopy


def table():
    """Exercise interleaved trees, deeper nesting, repeated views and literal tag identity."""

    def order(user, views, cards, plan):
        # The plan gives scan indices and depths explicitly. No tree traversal is needed.
        width = max(len(tag) for tag, _, _ in cards)
        stock = [(i, 0) for i in range(len(cards))]
        pages = []
        for view in views:
            rows = plan if view == "load" else stock
            lines = [cards[i][0].ljust(width + 2 + 2 * depth) + cards[i][1].strip() for i, depth in rows]
            pages.append("\n".join(lines))
        return {"user": user, "views": views, "cards": cards}, pages

    return [
        order(
            "owner",
            ["stock", "stock", "load", "load"],
            [
                ["7", "  Brass key", "007"],
                ["B4", "  Latch", "B"],
                ["B", " Stage door", None],
                ["007", "  Lock box", "07"],
                ["B9", " Hinge", "B"],
                ["07", " Safe", None],
                ["0012", "Dial", "07"],
            ],
            [(2, 0), (1, 1), (4, 1), (5, 0), (3, 1), (0, 2), (6, 1)],
        ),
        order(
            "owner",
            ["load", "stock", "load", "stock"],
            [
                ["06", "  Note", "05"],
                ["05", "Envelope", "04"],
                ["04", "  Folio", "03"],
                ["03", " Satchel", "02"],
                ["02", " Drawer", "01"],
                ["01", "Desk", None],
            ],
            [(5, 0), (4, 1), (3, 2), (2, 3), (1, 4), (0, 5)],
        ),
        order(
            "peer",
            ["load", "load", "stock"],
            [
                ["R", "  Puppet theatre", None],
                ["R3", " Wings", "R"],
                ["L1", "  Bell", "R8"],
                ["R8", " Orchestra", "R"],
                ["L2", " Bell", "R3"],
                ["C", "  Cord", "L1"],
                ["00", "  Bell", "R"],
                ["D", " Cord", "L2"],
            ],
            [(0, 0), (1, 1), (4, 2), (7, 3), (3, 1), (2, 2), (5, 3), (6, 1)],
        ),
        order(
            "peer",
            ["stock", "load", "load", "stock"],
            [
                ["0", "  North gate", None],
                ["12", " South gate", None],
                ["03", " West gate", None],
                ["1", "  East gate", None],
            ],
            [(0, 0), (1, 0), (2, 0), (3, 0)],
        ),
    ]


def flow():
    """Probe whole-sheet rejection and stable deduplication across nonadjacent exports."""

    def sheet(parcels, slots):
        return {"parcels": parcels, "slots": slots}

    def order(user, sheets, plan):
        request = {"user": user, "sheets": sheets}
        payload = [{"parcel": parcel, "slot": slot} for parcel, slot in plan]
        return deepcopy(request), deepcopy(payload)

    a = {"locker": "P032", "pack": ["tea", "jam", "tea"]}
    b = {"locker": "P032", "pack": ["tea", "tea", "jam"]}
    c = {"locker": "P032", "pack": ["tea", "jam"]}
    d = {"locker": "P201", "pack": ["tea", "jam", "tea"]}
    x, y, z = "08:10", "12:05", "16:55"
    return [
        order(
            "owner",
            [
                sheet([a, b, d], [x, y]),
                sheet([d, c], [z, x, y]),
                sheet([b, a, c, d], [y, x, x, z]),
                sheet([c, a], [x, x]),
            ],
            [(b, y), (a, x), (c, x), (d, z)],
        ),
        order(
            "owner",
            [
                sheet([d, a], [z, y]),
                sheet([], []),
                sheet([d, b, c, a, b], [x, y, y, z, y]),
                sheet([a, d, a], [y, z, x]),
            ],
            [(d, z), (a, y), (d, x), (b, y), (c, y), (a, z), (a, x)],
        ),
        order(
            "peer",
            [
                sheet([a], []),
                sheet([a, b, c, a], [x, x, x, x]),
                sheet([], [y, z]),
                sheet([d, a, b, d], [x, x, x, x]),
            ],
            [(a, x), (b, x), (c, x), (d, x)],
        ),
        order(
            "peer",
            [
                sheet([c, c, c, c], [z, z, z, z]),
                sheet([d, b, a], [z, x, y, x]),
                sheet([b, d, a, d], [x, z, y]),
                sheet([c, c, c], [z, z, z]),
            ],
            [(c, z)],
        ),
    ]
