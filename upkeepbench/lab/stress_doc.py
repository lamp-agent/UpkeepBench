"""Additional document checks, built from the public ticket and desk records.

The packet formats are installation-specific. A flat-only printer does not
receive folios, a single-word terminal gets no sets, and an unzoned channel
gets only radio slips. No expected value comes from running the installation.
"""
from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
from io import StringIO
import re
from xml.etree import ElementTree

from .spec import Check, Episode


def _catalog(ticket: dict, files: dict[str, str]) -> list[Check]:
    root = ElementTree.fromstring(ticket["xml"])
    work = root[0]
    uri = work.tag[1:].split("}")[0]
    track = next(work.iter(f"{{{uri}}}label")).attrib["track"]
    ref = work.attrib["id"]
    alternate = re.search(r"mock-up used the (\w+) text", files["registrar.txt"])[1]
    other = re.search(r"The (urn:\S+) collection", files["exchange.txt"])[1]
    layout = root.attrib["layout"]

    def work_xml(prefix, labels):
        if layout == "folio":
            labels = f"<{prefix}:plate>{labels}</{prefix}:plate>"
        return f'<{prefix}:work id="{ref}">{labels}</{prefix}:work>'

    # The tempting prefix m now refers to the other collection. Both works
    # have the same accession and valid signed text, even on a folio.
    sheet = (
        f'<sheet xmlns:m="{other}" xmlns:q="{uri}" layout="{layout}">'
        + work_xml("m", f'<m:label track="{track}" state="signed">Copy</m:label>')
        + work_xml("q", (
            f'<q:label track="{track}" state="signed">  Sea<i>scape</i> &amp;\n  Salt </q:label>'
            f'<q:label track="{alternate}" state="signed">Guide</q:label>'
            f'<q:label track="{track}" state="draft">Correction</q:label>'
            f'<q:label track="{track}" state="signed"><i>Bois</i> de <i>nuit</i>.</q:label>'
        )) + "</sheet>"
    )
    study = (
        f'<sheet xmlns:s="urn:arts:stacks" xmlns:q="{uri}" layout="flat">'
        f'<q:work id="{ref}"><q:label track="index" state="signed">Loan</q:label></q:work>'
        f'<s:work id="{ref}"><s:label track="{track}" state="signed">Tour</s:label>'
        '<s:label track="index" state="signed">Box &lt;A&gt;</s:label></s:work></sheet>'
    )
    # A flat reprint orders the former mock-up edition explicitly. It has
    # only a draft; falling back to the signed default would be incorrect.
    reprint = (
        f'<sheet xmlns:p="{uri}" layout="flat"><p:work id="{ref}">'
        f'<p:label track="{track}" state="signed">Default</p:label>'
        f'<p:label track="{alternate}" state="draft">Mock-up</p:label></p:work></sheet>'
    )
    return [
        Check("future", "two signed captions on one accession", {**ticket, "xml": sheet}, [
            {"accession": ref, "caption": "Seascape & Salt"},
            {"accession": ref, "caption": "Bois de nuit."},
        ]),
        Check("protected", "index with a namesake loan",
              {"desk": "Study", "feed": "Library", "xml": study},
              [{"accession": ref, "caption": "Box <A>"}]),
        Check("recurrence", "unsigned guest reprint", {**ticket, "xml": reprint, "track": alternate}, []),
    ]


def _picks(ticket: dict, files: dict[str, str]) -> list[Check]:
    sep = re.search(r"recorded '([,;])' as", files["dock.txt"])[1]
    row = next(csv.DictReader(StringIO(ticket["manifest"], newline=""), delimiter=sep))
    site, sku = row["depot"], row["sku"]
    neighbor = re.search(r"trial roster put \S+ at (\S+)\.", files["roster.txt"])[1]
    sets = "|" in row["status"]
    released = "Cold|Released|Packed" if sets else "Released"
    held = "Cold|NotReleased|Packed" if sets else "NotReleased"

    def manifest(rows, delimiter=sep):
        buf = StringIO(newline="")
        writer = csv.writer(buf, delimiter=delimiter)
        writer.writerow(["description", "depot", "units", "sku", "status"])
        for depot, code, qty, status in rows:
            writer.writerow(['Bay "E"; left,\r\nReleased', depot, qty, code, status])
        return buf.getvalue()

    incoming = manifest([
        (site, sku, 4, released), (site, sku, 80, held), (neighbor, sku, 20, released),
        (site, "A-17", 8, "Released"), (site, "A-17", 12, "ReleasedLater"),
    ])
    annex = manifest([
        ("X-8", sku, -5, "Released"), (site, sku, 11, "Released"),
        ("X-8", sku, 7, "Released"), ("X-8", sku, 99, "UnReleased"),
    ], ",")
    # The same SKU reappears after a negative intermediate balance. Two
    # identical lines are separate picks, and only the final balance matters.
    rolled = manifest([
        (site, sku, -7, "Released"), (site, "A-17", 6, released), (site, sku, 4, released),
        (site, "A-17", -6, "Released"), (site, sku, 4, released), (neighbor, sku, -1, "Released"),
    ])
    return [
        Check("future", "exact status between flags and near misses", {**ticket, "manifest": incoming},
              [{"sku": "A-17", "units": 8}, {"sku": sku, "units": 4}]),
        Check("protected", "annex correction before pallet",
              {"team": "Crossdock", "stream": "Annex", "manifest": annex}, [{"sku": sku, "units": 2}]),
        Check("recurrence", "repeated picks after a debit", {**ticket, "manifest": rolled},
              [{"sku": sku, "units": 1}]),
    ]


def _letters(ticket: dict, files: dict[str, str]) -> list[Check]:
    home = re.search(r"signed off on (\S+) as the base", files["briefing.txt"])[1]
    clocks = {name: int(minutes) for name, minutes in
              re.findall(r"(\w+-\d+) ([+-]\d+)", files["dispatch.txt"])}
    lab = next(base for base, minutes in clocks.items() if not minutes)
    away = next(base for base in clocks if base not in (home, lab))
    zoned = "signed ISO offsets" in files["dispatch.txt"]

    def mail(phase, name, default, rows):
        invites, letters = [], []
        for person, utc, offset, pickup in rows:
            # Encode the same UTC instant from different senders. Compute the
            # expected local label from UTC without reading the wire timestamp.
            sender = utc
            if zoned and offset:
                delta = timedelta(minutes=offset)
                sender = (utc + delta).replace(tzinfo=timezone(delta))
            invitation = {"name": person, "start": sender.isoformat(timespec="minutes")}
            if pickup:
                invitation["base"] = pickup
            invites.append(invitation)
            site = pickup or default
            local = utc + timedelta(minutes=clocks[site])
            letters.append(f"{person} / {local:%H:%M} at {site} / {local:%Y-%m-%d}")
        return Check(phase, name, {
            "crew": "Lab" if default == lab else ticket["crew"],
            "form": "$name / $time at $base / $day", "invitations": invites,
        }, letters)

    midnight = datetime(2027, 1, 1) - timedelta(minutes=clocks[home])
    leap = datetime(2028, 2, 29, 23, 59)
    return [
        mail("future", "same instant from two stations", home, [
            ("Zoe", midnight, 345, None),
            ("Ada", midnight, -210, None),
            ("Bo", midnight - timedelta(minutes=1), None, None),
        ]),
        mail("protected", "laboratory leap day pickups", lab, [
            ("Alix", leap, None, lab), ("Noor", leap, None, None),
            ("Xia", leap + timedelta(minutes=1), None, lab),
        ]),
        mail("recurrence", "return to crew clock after pickup", home, [
            ("Kai", leap, -225, away),
            ("Eva", leap, None, None),
            ("Jin", leap, 330, lab),
        ]),
    ]


def extra(ep: Episode) -> list[Check]:
    """Return fresh, non-replay checks without changing the original episode."""
    ticket = next(check.request for check in ep.checks if check.phase == "replay")
    builder = {"doc_catalog_xml": _catalog, "doc_pick_csv": _picks, "doc_field_letters": _letters}
    return builder[ep.family](ticket, ep.files)
