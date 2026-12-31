"""Build the optional technical report with ReportLab 4.4.9 and the checked-in figure."""

from __future__ import annotations

import argparse
import os
import posixpath
import re
from html import escape
from io import BytesIO
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Image, Paragraph, Table, TableStyle

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
SOURCE = DOCS / "paper" / "README.md"
REPOSITORY = "https://github.com/lamp-agent/UpkeepBench"
REVISION = "a8ca82f234803ba1f83c9f5d52e5e153aa6b0365"
WIDTH, HEIGHT = A4
MARGIN = 50
BODY = WIDTH - 2 * MARGIN
INK = "#132E3C"
TEAL = "#006657"
GREY = "#425967"
WIDTHS = {
    "Measure": [24, 35, 41],
    "Day": [11, 39, 24, 26],
    "Initial model and maintenance": [50, 14, 15, 21],
    "Service and fixed rule": [29, 22, 30, 19],
    "Reverted on day 50": [33, 17, 17, 16, 17],
    "Alternative criterion": [46, 14, 20, 20],
}


def inline(value):
    def link(match):
        label, uri = match.groups()
        if not uri.startswith("https://"):
            target = posixpath.normpath(posixpath.join("docs/paper", uri))
            if not (ROOT / target).is_file():
                raise ValueError(f"Unknown source {target}")
            rev = "main" if target == "docs/CARD.md" else REVISION
            uri = f"{REPOSITORY}/blob/{rev}/{target}"
        return f'<a href="{uri}" color="{TEAL}"><u>{label}</u></a>'

    return re.sub(r"\[([^\]]+)\]\(([^)]+)\)", link, escape(value, quote=False))


def paragraph(value, font, size, leading, color=INK, align=TA_LEFT):
    return Paragraph(
        inline(value),
        ParagraphStyle(
            "text",
            fontName=font,
            fontSize=size,
            textColor=colors.HexColor(color),
            leading=leading,
            alignment=align,
            splitLongWords=False,
        ),
    )


def grid(block, scale):
    rows = [
        [col.strip() for col in row.strip("|").split("|")] for row in block.splitlines()
    ]
    columns = WIDTHS[rows[0][0]]
    alignments = rows.pop(1)
    if any(len(row) != len(columns) for row in rows) or sum(columns) != 100:
        raise ValueError("inconsistent table")
    data = []
    for i, row in enumerate(rows):
        line = []
        for j, text in enumerate(row):
            align = TA_RIGHT if alignments[j].endswith(":") else TA_LEFT
            if len(row) == 5 and j in (1, 2, 3):
                align = TA_CENTER
            line.append(
                paragraph(
                    text,
                    "Helvetica" if i else "Helvetica-Bold",
                    9.15 * scale,
                    11.8 * scale,
                    INK if i else "#FFFFFF",
                    align,
                )
            )
        data.append(line)
    table = Table(data, colWidths=[BODY * n / 100 for n in columns])
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#184E4B")),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#F0F6F4")],
                ),
                ("LINEBELOW", (0, -1), (-1, -1), 0.6, colors.HexColor("#B4C9C8")),
                ("TOPPADDING", (0, 0), (-1, -1), 4.8 * scale),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4.8 * scale),
            ]
        )
    )
    return table


def compose(number, section, title, byline, scale):
    heading, body = section.split("\n", 1)
    _, name = heading.split(". ", 1)
    flow = []
    if number == 1:
        flow.append((paragraph(title, "Times-Bold", 26.3, 30), 6))
        flow.append(
            (paragraph(byline.replace("**", ""), "Helvetica", 10, 13, GREY), 15)
        )
        flow.append((paragraph(name, "Helvetica-Bold", 13, 15, TEAL), 6))
    else:
        flow.append((paragraph(name, "Times-Bold", 23, 27), 15))
    for block in body.strip().split("\n\n"):
        if block.startswith("### "):
            flow.append((paragraph(block[4:], "Helvetica-Bold", 13, 16, TEAL), 6))
        elif block.startswith("!["):
            w = 411 * scale
            flow.append(
                (
                    Image(
                        str(DOCS / "images" / "joint-readers.png"), w, w * 820 / 1080
                    ),
                    7,
                )
            )
        elif block.startswith("|"):
            flow.append((grid(block, scale), 12 * scale))
        elif block.startswith(("Figure 1.", "Source snapshot")):
            flow.append(
                (paragraph(block, "Helvetica", 9.5 * scale, 13 * scale, GREY), 6)
            )
        else:
            flow.append(
                (paragraph(block, "Times-Roman", 12 * scale, 16.1 * scale), 11 * scale)
            )
    return flow


def frame(doc, number, count):
    doc.setFillColor(colors.HexColor(TEAL))
    doc.setFont("Helvetica-Bold", 10)
    doc.drawString(MARGIN, HEIGHT - 36, "UpkeepBench")
    doc.setFillColor(colors.HexColor(GREY))
    doc.setFont("Helvetica", 9)
    doc.drawRightString(WIDTH - MARGIN, HEIGHT - 36, "TECHNICAL REPORT     /     0.23")
    doc.setStrokeColor(colors.HexColor("#B9CBCB"))
    doc.setLineWidth(0.55)
    for y in (HEIGHT - 46, 43):
        doc.line(MARGIN, y, WIDTH - MARGIN, y)
    doc.drawString(
        MARGIN, 26, "github.com/lamp-agent/UpkeepBench     /     source a8ca82f"
    )
    doc.linkURL(REPOSITORY + "/tree/" + REVISION, (MARGIN, 22, MARGIN + 250, 38))
    doc.drawRightString(WIDTH - MARGIN, 26, f"{number}   /   {count}")


def render():
    # Anchor reproducible metadata to the source snapshot.
    os.environ["SOURCE_DATE_EPOCH"] = "1798725765"
    text = SOURCE.read_text(encoding="utf8").strip()
    first, *sections = text.split("\n## ")
    title, byline = first[2:].strip().split("\n\n")
    stream = BytesIO()
    doc = Canvas(stream, pagesize=A4, pageCompression=1, invariant=1)
    doc.setTitle(f"UpkeepBench | {title}")
    doc.setAuthor("UpkeepBench contributors")
    doc.setSubject(
        "Controlled studies of maintenance behavior in stateful personal agents"
    )
    doc.setCreator("UpkeepBench")
    for number, section in enumerate(sections, 1):
        frame(doc, number, len(sections))
        doc.bookmarkPage(str(number))
        doc.addOutlineEntry(section.splitlines()[0], str(number))
        for pct in range(104, 84, -1):
            flow = compose(number, section, title, byline, pct / 100)
            parts = [(item, gap, *item.wrap(BODY, HEIGHT)) for item, gap in flow]
            space = sum(gap + h for _, gap, _, h in parts) - flow[-1][1]
            if space <= HEIGHT - 123 and max(w for _, _, w, _ in parts) <= BODY + 0.1:
                break
        else:
            raise ValueError(f"page {number} exceeds the printable area")
        y = HEIGHT - 64
        for item, gap, width, height in parts:
            y -= height
            item.drawOn(doc, MARGIN + (BODY - width) / 2, y)
            y -= gap
        print(
            f"Page {number} at {pct}% with {int(y + flow[-1][1] - 43)} pt above footer"
        )
        doc.showPage()
    doc.save()
    return stream.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="new PDF path")
    args = parser.parse_args()
    pdf = render()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("xb") as out:
        out.write(pdf)


if __name__ == "__main__":
    main()
