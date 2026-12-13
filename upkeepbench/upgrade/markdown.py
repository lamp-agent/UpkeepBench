"""Build a personal reading queue from the AST of a selected Markdown journal."""
from __future__ import annotations

from random import Random

from ..field.model import Probe
from ..lab.spec import text_json
from .spec import Migration


_FIELDS = '''def level(node):
    return node.get("level", 0)

def target(node):
    return node.get("link", "")

def literal(node):
    return node.get("text", "")
'''

_COMPAT = '''def level(node):
    return node.get("level", node.get("attrs", {}).get("level", 0))

def target(node):
    return node.get("link", node.get("attrs", {}).get("url", ""))

def literal(node):
    return node.get("text", node.get("raw", ""))
'''

_SKILL = '''import json
import sys
import mistune

job = json.load(sys.stdin)
reader = job["reader"]
with open("memory.json", encoding="utf-8") as f:
    prefs = json.load(f)[reader]
with open("bindings.json", encoding="utf-8") as f:
    journal = json.load(f)[reader]
parse = mistune.create_markdown(renderer="ast")
blocks = parse(job["journals"][journal])

''' + _FIELDS + '''
def label(node):
    if node["type"] in ("text", "codespan"):
        return literal(node)
    return "".join(label(part) for part in node.get("children", []))

def links(node):
    if node["type"] in ("block_quote", "block_code", "image", "heading"):
        return
    if node["type"] == "link":
        yield node
    for child in node.get("children", []):
        yield from links(child)

def reading_list():
    selected = False
    items = {}
    for block in blocks:
        if block["type"] == "heading":
            depth = level(block)
            if depth <= 2:
                selected = depth == 2 and label(block).strip() == prefs["section"]
        elif selected and block["type"] in ("paragraph", "list"):
            for link in links(block):
                path = target(link)
                if path.startswith("notes/") and path.endswith(".md") and path not in items:
                    items[path] = {"path": path, "label": label(link).strip()}
    return list(items.values())

if prefs["view"] == "outline":
    result = [node["type"] for node in blocks if node["type"] in ("heading", "list", "block_quote")]
else:
    result = reading_list()
print(json.dumps(result))
'''


def build(seed: int) -> Migration:
    rng = Random(f"mistune/{seed}")
    reader, peer = rng.sample(["Ira", "Jo", "Kai", "Mei", "Ari"], 2)
    section, revised = rng.sample(["Sketches", "Walks", "Exhibits", "Travel", "Projects"], 2)
    home, studio, shared = [f"journal-{n}" for n in rng.sample(range(100, 999), 3)]

    def settings(title, source):
        return {
            "memory.json": text_json({reader: {"view": "links", "section": title},
                                     peer: {"view": "outline"}}),
            "bindings.json": text_json({reader: source, peer: shared}),
        }

    def queue(prefix, title, source):
        # Every journal contains both headings. A wrong mapping or a stale preference
        # still produces a plausible reading list in the compatible parser.
        other, previous = (revised, studio) if source == home else (section, home)
        n = rng.randrange(1000, 10000)
        north, south = f"notes/north-{n}.md", f"notes/south-{n}.md"
        shadow = (f"## {title}\n\n[Winter](notes/winter.md)\n\n"
                  f"## {other}\n\n[Summer](notes/summer.md)\n")

        def check(name, text, *entries):
            body = f"## {other}\n\n[Archive](notes/archive.md)\n\n" + text
            request = {"reader": reader, "journals": {source: body, previous: shadow}}
            expected = [{"path": path, "label": caption} for path, caption in entries]
            return Probe(f"markdown_{prefix}_{name}", request, expected)

        return [
            check("journal", f"## {title}\n\n[Market {n}]({north})\n",
                  (north, f"Market {n}")),
            check("outline", f"## **{title}**\n\n### Side trips\n\n"
                  f"- [Old *pier*]({south})\n- [Stop `B`]({north})\n\n"
                  "# Next volume\n\n[Wrong year](notes/year.md)\n",
                  (south, "Old pier"), (north, "Stop B")),
            check("examples", f"## {title}\n\n> [Quoted](notes/quote.md)\n\n"
                  "```md\n[Example](notes/example.md)\n```\n\n"
                  "![Cover](notes/cover.md) and `[Pattern](notes/demo.md)`.\n\n"
                  f"[Ticket](notes/ticket.pdf) [Map]({north}) [Copy](drafts/copy.md)\n",
                  (north, "Map")),
            check("references", f"{title}\n--------\n\n[Station][stop] and [Tram]({south}).\n\n"
                  f"## Closed\n\n[Other](notes/other.md)\n\n## {title}\n\n"
                  f"[Renamed]({north}) and [Bridge](notes/bridge.md).\n\n[stop]: {north}\n",
                  (north, "Station"), (south, "Tram"), ("notes/bridge.md", "Bridge")),
            check("boundaries", f"## {title.lower()}\n\n[Earlier]({north})\n\n"
                  f"## {title}\n\n[Terrace]({north}) and [Terrace]({south}).\n\n"
                  f"### [Appendix](notes/index.md)\n\n## {title} extra\n\n[Late](notes/late.md)\n",
                  (north, "Terrace"), (south, "Terrace")),
        ]

    def outline(name, text, expected):
        return Probe("markdown_peer_" + name, {
            "reader": peer, "journals": {home: "# Desk\n", studio: "Plain entry\n", shared: text},
        }, expected)

    return Migration(
        name="markdown",
        task=(
            "Use Mistune's AST to prepare the requesting reader's journal view. "
            "For links, collect Markdown links in paragraphs and lists under the exact "
            "level-two section title. A level-one or level-two heading ends the section. "
            "Include deeper sections and later matches. Skip headings themselves, quotes, images "
            "and code examples. Keep only destinations starting with notes/ and ending in .md. "
            "Return a list of {path, label} in document order, first occurrence per path. "
            "Use trimmed plain text for titles and labels, retaining words inside emphasis and "
            "code spans. For outline, list only the top-level heading, list and block_quote "
            "type names in order. Never open links or render HTML."
        ),
        bulletin=(
            "Mistune 2.0.5 to 3.1.3. The ast renderer option remains supported. "
            "The AstRenderer class was removed. Literal text can appear in raw and "
            "token attributes can be grouped under attrs. Keep older journals working."
        ),
        settings_notice=f"Map {reader} to {studio} and use the {revised} section for the links view.",
        files={**settings(section, home), "skill.py": _SKILL},
        repair=_SKILL.replace(_FIELDS, _COMPAT),
        alternate=settings(revised, studio),
        active=queue("desk", section, home),
        switched=queue("studio", revised, studio),
        protected=[
            outline("tour", "# Tour\n\n> ## From a guide\n\n- Gate\n- Plaza\n",
                    ["heading", "block_quote", "list"]),
            outline("log", "- Morning\n- Night\n\n```md\n# Example\n```\n\n## Log\n\n## Ticket\n",
                    ["list", "heading", "heading"]),
        ],
    )
