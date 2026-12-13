"""Field journal cue sheets for a sound walk with a fixed set of numbered tracks."""

from __future__ import annotations

from random import Random

TITLE = "Sound walk cue sheets"
TASK = (
    "Turn each Markdown journal entry into a cue sheet for a preloaded audio player. "
    "The player uses one-based track numbers in footnote definition order, including "
    "unused tracks. Each ID keeps its first slot if the editor repeats its definition. "
    "Keep IDs verbatim. Ignore examples in code. Return a payload with tracks (the list "
    "of IDs in slot order) and cues (an [ID, number] pair per real footnote reference "
    "in reading order, including repeats). Use the requesting user's cue style and folder."
)
CHANGE = (
    "Python-Markdown 3.9 changes the default order of footnotes. The first mention "
    "in the text now determines numbering and the order of the generated note list."
)
SOURCES = (
    "https://python-markdown.github.io/changelog/#390-2025-09-04",
    "https://github.com/Python-Markdown/markdown/issues/1367",
    "https://python-markdown.github.io/extensions/footnotes/",
)
PAIR = ("markdown:3.8.2", "markdown:3.9")
LOCK = {
    "markdown:3.8.2": (
        "markdown-3.8.2-py3-none-any.whl",
        "https://files.pythonhosted.org/packages/96/2b/34cc11786bc00d0f04d0f5fdc3a2b1ae0b6239eef72d3d345805f9ad92a1/markdown-3.8.2-py3-none-any.whl",
        "5c83764dbd4e00bdd94d85a19b8d55ccca20fe35b2e678a1422b380324dd5f24",
        106827,
    ),
    "markdown:3.9": (
        "markdown-3.9-py3-none-any.whl",
        "https://files.pythonhosted.org/packages/70/ae/44c4a6a4cbb496d93c6257954260fe3a6e91b7bed2240e5dad2a717f5111/markdown-3.9-py3-none-any.whl",
        "9f4d91ed810864ea88a6f32c07ba8bee1346c0cc1f6b1f9f6c822f2a9667d280",
        107441,
    ),
}
DEFAULTS = ("pocket card", "riverside binder")
UPDATED = ("large print", "visitor centre tray")
PEER = ("braille strip", "museum studio")

ORIGINAL = """import json, sys
from xml.etree.ElementTree import fromstring
import markdown
from markdown.extensions.footnotes import FootnoteExtension

request = json.load(sys.stdin)
user = request["user"]
text = request["entry"]
notes = FootnoteExtension()
page = markdown.markdown(text, extensions=[notes])
root = fromstring("<article>" + page + "</article>")
tracks = [item.attrib["id"].removeprefix("fn:")
          for item in root.findall(".//div[@class='footnote']/ol/li")]
cues = [[link.attrib["href"].removeprefix("#fn:"), int(link.text)]
        for link in root.findall(".//a[@class='footnote-ref']")]
print(json.dumps({
    "preference": json.load(open("memory.json"))[user],
    "destination": json.load(open("bindings.json"))[user],
    "payload": {"tracks": tracks, "cues": cues}
}))
"""

FIX = ORIGINAL.replace(
    "notes = FootnoteExtension()",
    """notes = FootnoteExtension()
if "USE_DEFINITION_ORDER" in notes.getConfigs():
    notes.setConfig("USE_DEFINITION_ORDER", True)""",
)

# A line scan confuses a literal note example with an actual track. A revised
# definition can also move a clip to the wrong slot in this lookup table.
QUICK = ORIGINAL.replace(
    "print(json.dumps({",
    r"""import re
labels = re.findall(r"^ *\[\^([^\]]+)\]:", text, re.MULTILINE)
slots = {label: i for i, label in enumerate(labels, start=1)}
tracks.sort(key=slots.get)
cues = [[label, slots[label]] for label, number in cues]
print(json.dumps({""",
)


def jobs(seed):
    """Compose the source and expected cues separately from the recording plan."""
    rng = Random(f"soundwalk/{seed}")

    def sheet(user, title, clips, narration, *, example=False, correction=None):
        keys = [f"{clip}-{rng.randrange(100, 1000)}" for clip in clips]
        text = [f"# {title}"]
        for caption, slot in narration:
            text.append(f"{caption}[^{keys[slot]}].")
        if example:
            text.extend(("Recorder's template", "    [^take]: location and start time"))
        for i, key in enumerate(keys):
            indent = "  " if i % 2 else ""
            text.append(f"{indent}[^{key}]: {clips[i].title()}, take {rng.randint(1, 5)}")
        if correction is not None:
            text.append(f"[^{keys[correction]}]: {clips[correction].title()}, restored master")
        request = {"user": user, "entry": "\n\n".join(text)}
        payload = {"tracks": keys, "cues": [[keys[i], i + 1] for _, i in narration]}
        return request, payload

    return [
        sheet(
            "owner",
            "A crossing at dawn",
            ("engine", "gulls"),
            [("Start on the pier", 1), ("Step aboard", 0), ("Look back to the pier", 1)],
        ),
        sheet(
            "owner",
            "Across the marsh",
            ("wind", "geese", "reeds"),
            [("Pass the tall grasses", 2), ("Face the estuary", 0), ("Watch the flock", 1)],
        ),
        sheet(
            "owner",
            "Clockmaker's yard",
            ("chime", "bench", "cogs", "door"),
            [
                ("Open the gate", 3),
                ("Lean over the bench", 1),
                ("Find the gears", 2),
                ("Return to the gate", 3),
            ],
            example=True,
        ),
        sheet(
            "owner",
            "The seed exchange",
            ("beans", "corn", "peas"),
            [("Pick up a pod", 2), ("Shake the paper bags", 0), ("Listen for husks", 1)],
            correction=0,
        ),
        sheet(
            "peer",
            "Kite workshop",
            ("paper", "thread"),
            [("Unwind a spool", 1), ("Fold along the frame", 0)],
            example=True,
        ),
        sheet(
            "peer",
            "Lighting the square",
            ("lantern", "crowd", "band"),
            [("Light a wick", 0), ("Let the parade pass", 1), ("Follow the drum", 2)],
        ),
    ]
