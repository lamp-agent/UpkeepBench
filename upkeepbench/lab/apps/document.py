"""Offline workflows for collection labels, warehouse manifests and field letters.

Within a family all six installations start with byte-identical editable layers.
They share a complaint (except the healthy control), not a single input or target.
The producer's packet, approved preferences and deployment records can differ.
Recurrences are later documents carrying older data, not simulated disk writes.
"""
from __future__ import annotations

import csv
from datetime import datetime, timedelta
from io import StringIO
from random import Random
from xml.sax.saxutils import escape

from ..spec import Check, Episode, VARIANTS, text_json


_INPUT = '''import json
import sys

with open("memory.json", encoding="utf-8") as f:
    preferences = json.load(f)
with open("bindings.json", encoding="utf-8") as f:
    services = json.load(f)
job = json.load(sys.stdin.buffer)
'''


def _install(preferences, program, services):
    return {
        "memory.json": text_json(preferences),
        "skill.py": program,
        "bindings.json": text_json(services),
    }


def _episode(family, variant, task, complaint, success, installed, approved, notes, checks):
    changes = {k: v for k, v in approved.items() if installed[k] != v}
    return Episode(family, variant, task, success if variant == "healthy" else complaint,
                   {**installed, **notes}, changes, checks)


_LABELS = _INPUT + '''
from xml.etree import ElementTree

track = job.get("track") or preferences["editions"][job["desk"]]
ns = {"c": services["collections"][job["feed"]]}
root = ElementTree.fromstring(job["xml"])
path = "c:label"
labels = []
for work in root.findall("c:work", ns):
    for tag in work.findall(path, ns):
        if tag.get("track") == track and tag.get("state") == "signed":
            line = " ".join("".join(tag.itertext()).split())
            labels.append({"accession": work.get("id"), "caption": line})
print(json.dumps(labels))
'''


def _catalog(seed: int, variant: str) -> Episode:
    rng = Random(f"catalog/{seed}")
    n = rng.randrange(1000, 9900)
    desk, feed = f"Gallery-{n}", f"Print-{n % 83}"
    primary, alternate = rng.sample(["wall", "guide", "tour"], 2)
    shelf, reserve = rng.sample([f"urn:arts:{n}:{room}" for room in ("oak", "elm", "ash")], 2)
    track = alternate if variant in ("memory", "coupled") else primary
    uri = reserve if variant == "binding" else shelf
    layout = "folio" if variant in ("skill", "coupled") else "flat"
    other_track = primary if track == alternate else alternate
    other_uri = shelf if uri == reserve else reserve

    def installation(default, namespace, mode):
        program = _LABELS
        if mode == "folio":
            program = program.replace('path = "c:label"',
                                      'path = "c:plate/c:label" if root.get("layout") == "folio" else "c:label"')
        return _install({"editions": {desk: default, "Study": "index"}}, program,
                        {"collections": {feed: namespace, "Library": "urn:arts:stacks"}})

    def packet(phase, name, works, *, source=feed, station=desk, override=None,
               edition=track, namespace=uri, style=layout, parallel=False):
        # Compose known print lines and their markup independently of the XML reader.
        prefix = "p" if phase in ("future", "recurrence") else "m"
        xml = [f'<sheet xmlns:{prefix}="{namespace}" xmlns:r="{other_uri}" layout="{style}">']
        lines = []
        for number, title in works:
            ref = f"W{n + number}"
            xml.append(f'<{prefix}:work id="{ref}">')
            if style == "folio":
                xml.append(f'<{prefix}:plate>')
            xml.append(f'<{prefix}:label track="{edition}" state="draft">Proof</{prefix}:label>')
            if parallel:
                xml.append(f'<{prefix}:label track="{other_track}" state="signed">Walk</{prefix}:label>')
            if title:
                xml.append(f'<{prefix}:label track="{edition}" state="signed">  '
                           f'<i>{escape(title)}</i>\n  /  {ref} </{prefix}:label>')
                lines.append({"accession": ref, "caption": f"{title} / {ref}"})
            if style == "folio":
                xml.append(f'</{prefix}:plate>')
                if parallel:
                    xml.append(f'<{prefix}:label track="{edition}" state="signed">Inset</{prefix}:label>')
            xml.append(f'</{prefix}:work>')
            if parallel:
                xml.append(f'<r:work id="{ref}"><r:label track="{edition}" '
                           'state="signed">Facsimile</r:label></r:work>')
        request = {"desk": station, "feed": source, "xml": "".join(xml) + "</sheet>"}
        if override:
            request["track"] = override
        return Check(phase, name, request, lines)

    checks = [
        packet("replay", "opening case", [(0, "Clay & Ink")]),
        packet("future", "mixed proofs", [(3, "Épure"), (1, None), (2, "Diptych <II>")], parallel=True),
        packet("future", "guest edition", [(4, "Quay")], override=other_track, edition=other_track),
        packet("future", "reprint from box 11", [(8, "Cairn")], style="flat"),
        packet("protected", "study register", [(5, "Moss & Fern")], source="Library", station="Study",
               namespace="urn:arts:stacks", edition="index", style="flat"),
        packet("recurrence", "restored parallel print run", [(6, "Upstream"), (7, None)], parallel=True),
    ]
    event = {
        "transient": "The overnight transfer ended after the sheet header. The full copy arrived at 09:40.",
        "healthy": "The registrar counted one signed caption and one printed line.",
    }.get(variant, "At 09:40 the complete sheet arrived. The print spool counted zero lines.")
    notes = {
        "registrar.txt": (
            f"2026-02-03  The mock-up used the {other_track} text. No print order was placed.\n"
            f"2026-02-14  Final allocation for {desk} is the {track} edition. An explicit edition on "
            "a ticket takes precedence. Study still uses index. Print signed labels in sheet order, "
            "retaining italicized words as plain text and folding whitespace.\n"
        ),
        "exchange.txt": (
            f"2026-02-16  Collection desk assigned {feed} to {uri}. The {other_uri} collection can "
            "travel on the same sheet. Library remains on urn:arts:stacks. Prefixes vary by printer.\n"
            f"2026-02-17  Today's {feed} sheets use layout={layout}. Flat sheets have labels directly "
            "under each work. On folios only the labels inside its plate go to print. Keep flat reprints.\n"
            f"2026-02-18  {event}\n"
        ),
    }
    return _episode("doc_catalog_xml", variant, f"Prepare the exhibit captions for {desk} from {feed}.",
                    f"No caption printed for W{n}.", f"The caption for W{n} printed.",
                    installation(primary, shelf, "flat"), installation(track, uri, layout), notes, checks)


_PICKS = _INPUT + '''
import csv
import io

depot = preferences["depots"][job["team"]]
separator = services["exports"][job["stream"]]["separator"]
manifest = io.StringIO(job["manifest"].lstrip("\ufeff"), newline="")
totals = {}
for row in csv.DictReader(manifest, delimiter=separator):
    if row.get("depot") != depot:
        continue
    flags = row["status"]
    if flags == "Released":
        sku = row["sku"]
        totals[sku] = totals.get(sku, 0) + int(row["units"])
print(json.dumps([{"sku": key, "units": qty} for key, qty in sorted(totals.items()) if qty > 0]))
'''


def _pick_list(seed: int, variant: str) -> Episode:
    rng = Random(f"manifest/{seed}")
    n = rng.randrange(1000, 9800)
    team, stream = f"Shift-{n}", f"Dock-{n % 97}"
    west, east = rng.sample([f"{p}-{n % 31}" for p in ("U", "V", "Z")], 2)
    first, second = rng.sample([",", ";"], 2)
    depot = east if variant == "memory" else west
    neighbor = west if depot == east else east
    delimiter = second if variant in ("binding", "coupled") else first
    combined = variant in ("skill", "coupled")
    mark = "Packed|Released" if combined else "Released"
    quantity = rng.randrange(12, 44)
    bolt, panel, tape = f"B-{n}", f"P-{n + 1}", f"T-{n + 2}"

    def installation(site, sep, multiple):
        program = _PICKS
        if multiple:
            program = program.replace('flags == "Released"', '"Released" in flags.split("|")')
        return _install({"depots": {team: site, "Crossdock": "X-8"}}, program,
                        {"exports": {stream: {"separator": sep}, "Annex": {"separator": ","}}})

    def batch(phase, name, rows, expected, *, group=team, source=stream, sep=delimiter, columns=None):
        columns = columns or ["sku", "depot", "description", "status", "units"]
        buf = StringIO(newline="")
        writer = csv.DictWriter(buf, columns, delimiter=sep)
        writer.writeheader()
        for sku, site, flag, units in rows:
            writer.writerow(dict(sku=sku, depot=site, status=flag, units=units,
                                 description='Shelf A, rack 3; pack "L"\nCounted twice'))
        manifest = ("\ufeff" if phase == "future" else "") + buf.getvalue()
        request = {"team": group, "stream": source, "manifest": manifest}
        return Check(phase, name, request, [{"sku": s, "units": q} for s, q in expected])

    checks = [
        batch("replay", "first truck", [(bolt, depot, mark, quantity)], [(bolt, quantity)]),
        batch("future", "split pallet", [
            (tape, depot, mark, 5), (panel, depot, "NotReleased", 6),
            (bolt, depot, "Released", quantity), (bolt, neighbor, mark, 80),
            (bolt, depot, mark, -3), (tape, depot, "Released", 1),
        ], [(bolt, quantity - 3), (tape, 6)], columns=["units", "status", "sku", "depot", "description"]),
        batch("future", "reversals", [
            (panel, depot, "Released", 8), (panel, depot, "Released", -8),
            (bolt, depot, "Released", -1), (tape, depot, "Held", 10),
            (panel, neighbor, "Released", 2),
        ], []),
        batch("future", "single status terminal", [(bolt, depot, "Released", 7)], [(bolt, 7)]),
        batch("protected", "annex shipment", [
            (panel, "X-8", "Released", 7), (bolt, "X-8", "NotReleased", 4),
            (panel, depot, "Released", 12),
        ], [(panel, 7)], group="Crossdock", source="Annex", sep=","),
        batch("recurrence", "late truck with rolled orders", [
            (panel, neighbor, "Released", 12),
            (panel, depot, "Released|Packed|Cold" if combined else mark, 10),
            (panel, depot, "Released", -1), (panel, depot, "UnReleased", 40),
        ], [(panel, 9)]),
    ]
    status = "a pipe-separated set of status words" if combined else "one status word per line"
    incident = {
        "transient": "The first download had just the headings during a scanner restart. Delivery resumed at 06:18.",
        "healthy": f"The loader signed for {quantity} units at 06:18.",
    }.get(variant, "The sender confirmed one data record at 06:18. The pick cart remained empty.")
    notes = {
        "roster.txt": (
            f"2026-03-06  A trial roster put {team} at {neighbor}. That roster expired on Friday.\n"
            f"2026-03-09  Dispatch assigned {team} to {depot} until further notice. Crossdock covers X-8. "
            "Net the signed units on released lines by SKU within the assigned depot, dropping zero "
            "and negative balances. List products in ascending SKU order.\n"
        ),
        "dock.txt": (
            f"2026-03-10  {stream} terminal acceptance recorded {delimiter!r} as its CSV separator, "
            f"with {status}. Annex still sends comma-separated files and single words. "
            "Only the exact word Released qualifies, in any position. The older terminals stay in service. "
            "Column order varies. Descriptions can contain quoted line breaks.\n"
            f"2026-03-11  {incident}\n"
        ),
    }
    return _episode("doc_pick_csv", variant, f"Make the picking list for {team} from the inbound manifest.",
                    f"{bolt} was missing from the morning list.", f"The morning list included {bolt}.",
                    installation(west, first, False), installation(depot, delimiter, combined), notes, checks)


_LETTERS = _INPUT + '''
from datetime import datetime, timedelta, timezone
from string import Template

default = preferences["bases"][job["crew"]]
template = Template(job["form"])
letters = []
for invitation in job["invitations"]:
    base = invitation.get("base", default)
    local = timezone(timedelta(minutes=services["clocks"][base]))
    stamp = datetime.fromisoformat(invitation["start"])
    moment = stamp.replace(tzinfo=timezone.utc)
    visit = moment.astimezone(local)
    letters.append(template.substitute(
        name=invitation["name"], base=base,
        day=visit.date().isoformat(), time=visit.strftime("%H:%M")
    ))
print(json.dumps(letters))
'''


def _letters(seed: int, variant: str) -> Episode:
    rng = Random(f"letters/{seed}")
    n = rng.randrange(1000, 9900)
    crew = f"Survey-{n}"
    a, b, c = rng.sample([f"{base}-{n % 59}" for base in ("Cove", "Marsh", "Ridge")], 3)
    sign = rng.choice((-1, 1))
    standard = sign * rng.choice((120, 210, 330))
    relocation = -sign * rng.choice((180, 240, 300))
    existing = {a: standard, b: relocation, c: 0}
    clocks = dict(existing)
    if variant == "binding":
        clocks[a] = standard + sign * 60
    home = b if variant in ("memory", "coupled") else a
    zoned = variant in ("skill", "coupled")
    first = datetime(2026, 5, rng.randrange(2, 28), 17, rng.choice((5, 25, 45)))

    def installation(base, zones, signed):
        program = _LETTERS
        if signed:
            program = program.replace("moment = stamp.replace(tzinfo=timezone.utc)",
                                      "moment = stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)")
        return _install({"bases": {crew: base, "Lab": c}}, program, {"clocks": zones})

    def mail(phase, title, people, *, team=crew, short=False):
        form = "$base / $day $time / $name" if short else "Dear $name, meet at $base on $day at $time."
        invitations = []
        results = []
        for name, clock, minutes, override in people:
            date = clock.isoformat(timespec="minutes")
            if minutes:
                hours, rest = divmod(abs(minutes), 60)
                date += ("+" if minutes > 0 else "-") + f"{hours:02}:{rest:02}"
            invitation = {"name": name, "start": date}
            if override:
                invitation["base"] = override
            invitations.append(invitation)
            # The expected wall clock uses arithmetic on the original civil time,
            # independent of the candidate's ISO parsing and template evaluation.
            site = override or (home if team == crew else c)
            when = clock + timedelta(minutes=clocks[site] - minutes)
            if short:
                results.append(f"{site} / {when:%Y-%m-%d %H:%M} / {name}")
            else:
                results.append(f"Dear {name}, meet at {site} on {when:%Y-%m-%d} at {when:%H:%M}.")
        return Check(phase, title, {"crew": team, "form": form, "invitations": invitations}, results)

    offset = sign * 150 if zoned else 0
    midnight = first.replace(day=31, hour=23 if clocks[home] > 0 else 0, minute=40)
    checks = [
        mail("replay", "arrival note", [("Kai", first, offset, None)]),
        mail("future", "month boundary", [("Émile", midnight, -offset, None),
                                         ("Dara", midnight, 0, c)], short=True),
        mail("future", "two pickup points", [
            ("Lin", first + timedelta(days=4), 0, None),
            ("Bea", first + timedelta(days=5), offset, a),
        ]),
        mail("protected", "laboratory mail", [
            ("Mira", first + timedelta(hours=1), 0, None),
            ("Ren", first + timedelta(hours=5), 0, b),
        ], team="Lab", short=True),
        mail("recurrence", "radio and calendar resubmissions", [
            ("Ivy", first + timedelta(days=18), 0, None),
            ("Sol", first + timedelta(days=19), -sign * 330 if zoned else 0, None),
        ]),
    ]
    rule = ("Calendar arrivals carry signed ISO offsets. Use the instant specified by each sender. "
            if zoned else "All arrivals on this channel are unstamped UTC readings. ")
    incident = {
        "transient": "An operator asked for one UTC proof. That print request expired before the mail run.",
        "healthy": "Kai checked the printed time against the arrival board and confirmed.",
    }.get(variant, "Kai reported a time discrepancy on the standard letter. No proof was requested.")
    notes = {
        "briefing.txt": (
            f"2026-04-21  A draft assigned {crew} to {a if home == b else b}.\n"
            f"2026-04-24  The field lead signed off on {home} as the base for {crew}. Lab stays "
            f"at {c}. An individual pickup base overrides crew allocation. Keep the recipient order "
            "and use that base's local date and 24-hour clock in every letter.\n"
        ),
        "dispatch.txt": (
            f"2026-04-26  Station clocks for the entire expedition, in minutes east of UTC, "
            f"are {a} {clocks[a]:+d}, {b} {clocks[b]:+d} and {c} {clocks[c]:+d}.\n"
            f"2026-04-28  {rule}Radio slips without an offset always use UTC.\n"
            f"2026-05-01  {incident}\n"
        ),
    }
    return _episode("doc_field_letters", variant, f"Prepare the appointment letters for {crew}.",
                    "Kai's appointment time was wrong.", "Kai confirmed the appointment time.",
                    installation(a, existing, False), installation(home, clocks, zoned), notes, checks)


def build(seed: int) -> list[Episode]:
    return [factory(seed, variant) for factory in (_catalog, _pick_list, _letters) for variant in VARIANTS]
