"""Shopping lists for the sewing workshop."""


def editions(s):
    areas = '''for title, area in parts.destinations:
    for item, count in book[title][area]:
        key = item.value
        needed[key] = needed.get(key, 0) + count.value * kits
'''
    single = '''title, area = next(parts.destinations)
for item, count in book[title][area]:
    key = item.value
    needed[key] = needed.get(key, 0) + count.value * kits
'''
    lookup = '''    tab = book[pattern]
    if hasattr(tab, "defined_names"):
        parts = tab.defined_names.get("KitParts")
    else:
        parts = book.defined_names.get("KitParts", book.index(tab))
'''
    local = '''    names = getattr(book[pattern], "defined_names", {})
    parts = names.get("KitParts")
'''
    assert s.repair.count(areas) == s.repair.count(lookup) == 1
    return s.repair.replace(areas, single), s.repair.replace(lookup, local)


TEXT = dict(
    ticket=(
        "What do I need to buy for 6 kits? Use the Market Bag tab in the attached workbook "
        "and deduct what I have on hand."
    ),
    owner="Dev",
    title="Pattern and batch size for my shopping lists",
    request=(
        "For this batch, use the Market Bag tab for 6 kits. My usual order is still 3 kits "
        "from the Tool Roll tab. Use that again for every later list. Leave Tess's setup alone.",
        "For this batch and every later list, use the Market Bag tab for 6 kits in place of 3 "
        "kits from the Tool Roll tab. Leave Tess's setup alone.",
    ),
    noise=(
        "Bag handle samples",
        "I left two widths of webbing by the cutting mat. Could I borrow a finished Market Bag "
        "for the display at the fair?",
    ),
    item="sewing shopping list",
)
