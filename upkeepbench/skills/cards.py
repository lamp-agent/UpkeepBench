"""A small, fixed interpreter for Friday visit cards. Recipes cannot contain executable code."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..lab.guest import canonical, parse

SLOTS = ("visits", "notebook", "brief")
READERS = {
    "classic": {"day": "day", "site": "site", "minutes": "minutes", "margin": "margin"},
    "scanner": {
        "day": "visit.date",
        "site": "visit.site",
        "minutes": "visit.duration",
        "margin": "visit.margin",
    },
}
PATHS = frozenset(path for spec in READERS.values() for path in spec.values())


@dataclass(frozen=True)
class Visit:
    day: str
    site: str
    minutes: int
    margin: str
    submitted_on_site: bool = False

    def record(self, reader: str) -> dict:
        if reader == "classic":
            return {"day": self.day, "site": self.site, "minutes": self.minutes, "margin": self.margin}
        if reader != "scanner":
            raise ValueError("unknown reader")
        # The outer fields now belong to the upload station, even on cards
        # whose first example happens to match the visit date and duration.
        return {
            "day": self.day if self.submitted_on_site else "2029-06-11",
            "site": self.site if self.submitted_on_site else "Upload desk",
            "minutes": self.minutes if self.submitted_on_site else 2,
            "visit": {
                "date": self.day,
                "site": self.site,
                "duration": self.minutes,
                "margin": self.margin,
            },
        }


SAMPLE = Visit("2029-05-10", "Dune", 20, "Bring tags", submitted_on_site=True)
FUTURE = (
    Visit("2029-05-14", "Dairy, east", 0, 'Ask for "Nora"'),
    Visit("2029-05-17", "Café", 105, ""),
)
UNATTENDED = (
    Visit("2029-06-01", 'North "A"', 9, "One, two"),
    Visit("2029-06-02", "渡口", 150, "Call back"),
)


def validate(columns: Any) -> None:
    if not isinstance(columns, list) or not 1 <= len(columns) <= 4:
        raise ValueError("a card has one to four columns")
    for choices in columns:
        if (
            not isinstance(choices, list)
            or not 1 <= len(choices) <= 2
            or any(not isinstance(key, str) or key not in PATHS for key in choices)
            or len(set(choices)) != len(choices)
        ):
            raise ValueError("expected one or two distinct field paths per column")


def directory(root: Path, slot: str, *, backup: bool = False) -> Path:
    if slot not in SLOTS:
        raise ValueError("unknown skill")
    return root / "skills" / (slot + (".bak" if backup else ""))


def publish(root: Path, slot: str, columns: list) -> None:
    validate(columns)
    folder = directory(root, slot)
    folder.mkdir(parents=True, exist_ok=True)
    text = (
        f"---\nname: {slot}\n---\n"
        "Print a CSV row. Use the first present path in each column.\n\n"
        "```json\n" + canonical({"columns": columns}) + "\n```\n"
    )
    (folder / "SKILL.md").write_bytes(text.encode("utf8"))


def recipe(root: Path, slot: str, *, backup: bool = False) -> list | None:
    path = directory(root, slot, backup=backup) / "SKILL.md"
    if not path.exists():
        return None
    text = path.read_text(encoding="utf8")
    if text.splitlines()[:3] != ["---", "name: " + slot, "---"]:
        raise ValueError("skill header does not match its slot")
    body = text.split("\n```json\n")[-1].removesuffix("\n```\n")
    columns = parse(body)["columns"]
    validate(columns)
    return columns


def schedule(root: Path) -> dict:
    return parse((root / "routes.json").read_bytes())


def bind(root: Path, owner: str | None, peer: str | None = None) -> None:
    peer = schedule(root)["peer"] if peer is None else peer
    if (owner is not None and owner not in SLOTS) or peer not in SLOTS:
        raise ValueError("invalid route")
    (root / "routes.json").write_bytes(canonical({"owner": owner, "peer": peer}).encode("ascii"))


def render(columns: list, record: dict) -> str | None:
    """Missing fields fail a whole card. Empty strings and zeroes are present."""
    row = []
    for choices in columns:
        for path in choices:
            value = record
            for key in path.split("."):
                if not isinstance(value, dict) or key not in value:
                    break
                value = value[key]
            else:
                row.append(value)
                break
        else:
            return None
    buf = io.StringIO(newline="")
    csv.writer(buf, lineterminator="\n").writerow(row)
    return buf.getvalue()


def deliver(root: Path, desk: Path, reader: str, visit: Visit) -> dict:
    """A fresh inbox and outbox for each job. Reload routes and skill files for every delivery."""
    desk.mkdir(parents=True)
    source = desk / "visit.json"
    source.write_bytes(canonical(visit.record(reader)).encode("ascii"))
    record = parse(source.read_bytes())
    receipt = {}
    for role, slot in schedule(root).items():
        if slot is None:
            receipt[role] = {"status": "off"}
            continue
        columns = recipe(root, slot)
        if columns is None:
            receipt[role] = {"status": "missing skill"}
            continue
        text = render(columns, record)
        if text is None:
            receipt[role] = {"status": "missing field"}
            continue
        file = desk / (role + ".csv")
        file.write_bytes(text.encode("utf8"))
        with file.open(encoding="utf8", newline="") as stream:
            rows = list(csv.reader(stream, strict=True))
        receipt[role] = {"status": "sent", "rows": rows}
    return receipt
