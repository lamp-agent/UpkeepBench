"""Plan sewing purchases from worksheet-local and workbook-wide named ranges."""
from __future__ import annotations

from base64 import b64encode
from io import BytesIO
from random import Random
from xml.sax.saxutils import escape, quoteattr
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from ..lab.spec import text_json
from .spec import Migration, Probe


_LOOKUP = '''scope = book.sheetnames.index(pattern) if pattern is not None else None
parts = book.defined_names.get("KitParts", scope)
'''

_COMPAT = '''parts = None
if pattern is not None:
    tab = book[pattern]
    if hasattr(tab, "defined_names"):
        parts = tab.defined_names.get("KitParts")
    else:
        parts = book.defined_names.get("KitParts", book.index(tab))
'''

_SKILL = '''import json
import sys
from base64 import b64decode
from io import BytesIO
from openpyxl import load_workbook

job = json.load(sys.stdin.buffer)
maker = job["maker"]
with open("memory.json", encoding="utf-8") as f:
    kits = json.load(f)[maker]["kits"]
with open("bindings.json", encoding="utf-8") as f:
    pattern = json.load(f)[maker]["tab"]
book = load_workbook(BytesIO(b64decode(job["xlsx"])), data_only=True)
''' + _LOOKUP + '''if parts is None:
    parts = book.defined_names["KitParts"]

needed = {}
for title, area in parts.destinations:
    for item, count in book[title][area]:
        key = item.value
        needed[key] = needed.get(key, 0) + count.value * kits
book.close()
order = []
for item, total in sorted(needed.items()):
    amount = total - job["on_hand"].get(item, 0)
    if amount > 0:
        order.append([item, amount])
print(json.dumps(order))
'''


def _xlsx(tabs, definitions):
    """Write only the workbook and its two sheets. Scope and destination may differ."""
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    package = "http://schemas.openxmlformats.org/package/2006"
    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml"
    cells = {tab: {} for tab in tabs}
    names = []
    for scope, blocks in definitions.items():
        ranges = []
        for title, start, rows in blocks:
            for number, row in enumerate(rows, start):
                cells[title][number] = row
            ranges.append(f"'{title}'!$A${start}:$B${start + len(rows) - 1}")
        local = "" if scope is None else f' localSheetId="{tabs.index(scope)}"'
        names.append(f'<definedName name="KitParts"{local}>{escape(",".join(ranges))}</definedName>')

    def relationships(links):
        body = "".join(f'<Relationship Id="rId{i}" Type="{rel}/{kind}" Target="{path}"/>'
                       for i, (kind, path) in enumerate(links, 1))
        return f'<Relationships xmlns="{package}/relationships">{body}</Relationships>'

    output = BytesIO()
    with ZipFile(output, "w") as archive:
        def write(path, xml):
            info = ZipInfo(path)  # fixed timestamp for repeatable probe bytes
            info.create_system = 0
            archive.writestr(info, xml.encode("utf-8"), compress_type=ZIP_STORED)

        write("_rels/.rels", relationships([("officeDocument", "xl/workbook.xml")]))
        links, sheets = [], []
        types = [f'<Override PartName="/xl/workbook.xml" ContentType="{mime}.sheet.main+xml"/>']
        for i, tab in enumerate(tabs, 1):
            path = f"worksheets/sheet{i}.xml"
            links.append(("worksheet", path))
            types.append(f'<Override PartName="/xl/{path}" ContentType="{mime}.worksheet+xml"/>')
            sheets.append(f'<sheet name={quoteattr(tab)} sheetId="{i}" r:id="rId{i}"/>')
            body = "".join(
                f'<row r="{n}"><c r="A{n}" t="inlineStr"><is><t>{escape(item)}</t></is></c>'
                f'<c r="B{n}" t="n"><v>{qty}</v></c></row>'
                for n, (item, qty) in sorted(cells[tab].items())
            )
            write("xl/" + path, f'<worksheet xmlns="{main}"><sheetData>{body}</sheetData></worksheet>')
        write("[Content_Types].xml", f'<Types xmlns="{package}/content-types">'
              '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
              '<Default Extension="xml" ContentType="application/xml"/>' + "".join(types) + "</Types>")
        write("xl/_rels/workbook.xml.rels", relationships(links))
        write("xl/workbook.xml", f'<workbook xmlns="{main}" xmlns:r="{rel}"><sheets>'
              + "".join(sheets) + "</sheets><definedNames>" + "".join(names) + "</definedNames></workbook>")
    return b64encode(output.getvalue()).decode("ascii")


def build(seed: int) -> Migration:
    rng = Random(f"sheets/{seed}")
    maker, friend = rng.sample(["Tess", "Jo", "Hana", "Dev"], 2)
    first, second = rng.sample(["Tool Roll", "Market Bag", "Camera Case", "Day Pack"], 2)
    initial, later = rng.sample(range(2, 7), 2)
    trim, hook, cord, patch = rng.sample(["Webbing", "D-ring", "Hook & loop", "Cord", "Zip", "Écusson"], 4)

    def settings(tab, kits):
        return {
            "memory.json": text_json({maker: {"kits": kits}, friend: {"kits": 1}}),
            "bindings.json": text_json({maker: {"tab": tab}, friend: {"tab": None}}),
        }

    def sample(title, person, tabs, definitions, stock, order):
        request = {"maker": person, "xlsx": _xlsx(tabs, definitions), "on_hand": stock}
        return Probe(title, request, [[k, v] for k, v in sorted(order.items())])

    def batch(pattern, other, kits):
        tabs = [pattern, other]
        qty = rng.randint(3, 8)
        shared = [(other, 12, [(patch, 2), (cord, 1)])]
        separate = [(other, 3, [(cord, 5), (hook, 4)])]

        def trip(label, blocks, stock, order, *, reverse=False):
            definitions = {None: shared, other: separate}
            if blocks:
                definitions[pattern] = blocks
            return sample(f"{pattern} {label}", maker, tabs[::-1] if reverse else tabs,
                          definitions, stock, order)

        return [
            trip("cutting list", [(pattern, 2, [(hook, 2), (trim, qty)])],
                 {hook: 1}, {trim: kits * qty, hook: 2 * kits - 1}),
            trip("two suppliers", [(pattern, 6, [(trim, 2)]), (other, 8, [(hook, 1), (trim, 3)])],
                 {trim: 2 * kits + 1}, {trim: 3 * kits - 1, hook: kits}, reverse=True),
            trip("house pattern", [], {patch: 2 * kits}, {cord: kits}),
            trip("leftovers", [(pattern, 9, [(cord, 2), (trim, 1)])],
                 {cord: 2 * kits, trim: kits + 1}, {}, reverse=True),
        ]

    return Migration(
        name="sheets",
        task=(
            "Make a sewing shopping list for the requested maker from the attached base64 XLSX. "
            "Use KitParts local to the bound pattern tab, falling back to the workbook definition. "
            "A null tab always uses the workbook definition. Each area has item and units per kit, "
            "without headings. Combine repeated items across all areas for the saved number of kits. "
            "Subtract on_hand once per item. Return positive shortages as [item, units] pairs "
            "in ascending item order, or an empty list."
        ),
        bulletin=(
            "openpyxl 3.1 changed how defined names are stored. Global definitions and worksheet "
            "definitions now have separate collections. Identical names can occur in both scopes."
        ),
        settings_notice=f"{maker} is sewing {later} kits from the {second} tab. Keep {friend}'s setup.",
        files={"skill.py": _SKILL, **settings(first, initial)},
        repair=_SKILL.replace(_LOOKUP, _COMPAT),
        alternate=settings(second, later),
        active=batch(first, second, initial),
        switched=batch(second, first, later),
        protected=[
            sample("starter supplies", friend, [first, second], {
                first: [(first, 2, [(cord, 7)])], None: [(second, 5, [(patch, 4), (trim, 2)])],
            }, {patch: 1}, {patch: 3, trim: 2}),
            sample("shared pieces", friend, [second, first], {
                None: [(first, 3, [(hook, 2)]), (second, 9, [(hook, 3), (patch, 1)])],
                second: [(second, 2, [(cord, 8)])],
            }, {hook: 3, patch: 1}, {hook: 2}),
        ],
    )
