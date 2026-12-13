"""A personal digest of saved Jupyter results. See docs/sources/notebooks.md."""
from __future__ import annotations

from random import Random

from ..lab.spec import text_json
from .model import Probe, Scenario


_START = '''import json
import sys

with open("memory.json", encoding="utf-8") as f:
    tags = json.load(f)["tags"]
with open("bindings.json", encoding="utf-8") as f:
    shelves = json.load(f)["shelves"]
job = json.load(sys.stdin)
reader = job["reader"]
book = job["notebooks"].get(shelves[reader], {})
'''

_V3 = '''
def cells():
    for sheet in book.get("worksheets", []):
        yield from sheet["cells"]

def result(output):
    if output["output_type"] == "pyout":
        return output["prompt_number"], output.get("text", "")
'''

_V4 = '''
def cells():
    yield from book["cells"]

def result(output):
    if output["output_type"] == "execute_result":
        return output["execution_count"], output["data"].get("text/plain", "")
'''

_SUMMARY = '''
digest = []
for cell in cells():
    if cell["cell_type"] != "code" or tags[reader] not in cell["metadata"].get("tags", []):
        continue
    for output in cell["outputs"]:
        pair = result(output)
        if pair is None:
            continue
        run, parts = pair
        text = "".join(parts).strip()
        if text:
            digest.append({"run": run, "text": text})
print(json.dumps(digest))
'''


def _branch(body):
    return "".join("    " + line if line.strip() else line for line in body.lstrip().splitlines(True))


def _notebook(version, *sheets):
    book = {"nbformat": version, "nbformat_minor": 0, "metadata": {}}
    if version == 3:
        book["worksheets"] = [{"cells": rows} for rows in sheets]
    else:
        book["cells"] = [cell for rows in sheets for cell in rows]
    return book


def _code(version, tags, run, text, *, extras=False):
    """Construct notebook records only. The code cell contains an inert identifier."""
    outputs = []
    row = {"cell_type": "code", "metadata": {"tags": tags}, "outputs": outputs}
    if version == 3:
        row.update(language="python", input="observation", prompt_number=run)
        if extras:
            outputs.extend([{"output_type": "stream", "stream": "stdout", "text": "ready"},
                            {"output_type": "display_data", "text": "chart preview"}])
        result = {"output_type": "pyout", "prompt_number": run, "html": "<b>chart</b>"}
        if text is not None:
            result["text"] = text
    else:
        row.update(source="observation", execution_count=run)
        if extras:
            outputs.extend([{"output_type": "stream", "name": "stdout", "text": "ready"},
                            {"output_type": "display_data", "metadata": {},
                             "data": {"text/plain": "chart preview"}}])
        data = {"text/html": "<b>chart</b>"}
        if text is not None:
            data["text/plain"] = text
        result = {"output_type": "execute_result", "execution_count": run,
                  "metadata": {}, "data": data}
    outputs.append(result)
    return row


def build(seed: int) -> Scenario:
    rng = Random(f"notebooks/{seed}")
    reader, colleague = rng.sample(["Asha", "Paz", "Mika", "Sam"], 2)
    tag, next_tag, peer_tag = rng.sample(["timing", "orbit", "focus", "survey", "optics"], 3)
    shelf, next_shelf, peer_shelf = [f"obs-{n}" for n in rng.sample(range(100, 1000), 3)]

    def settings(topic, source):
        return {"memory.json": text_json({"tags": {reader: topic, colleague: peer_tag}}),
                "bindings.json": text_json({"shelves": {reader: source, colleague: peer_shelf}})}

    files = {**settings(tag, shelf), "skill.py": _START + _V3 + _SUMMARY}
    fix = (_START + '\nif book.get("nbformat") == 4:\n' + _branch(_V4)
           + 'else:\n' + _branch(_V3) + _SUMMARY)

    def probes(name, version, topic, source):
        n = rng.randrange(20, 90)
        target = f"Field {rng.randrange(1000, 9999)}"

        def cell(run, text, *, labels=None, extras=False):
            return _code(version, [topic] if labels is None else labels, run, text, extras=extras)

        def case(label, rows, expected, following=None):
            sheets = [rows] if following is None else [rows, following]
            books = {source: _notebook(version, *sheets)}
            if source == next_shelf:
                # Both the old source and old tag still yield plausible, different notes.
                books[shelf] = _notebook(version, [cell(6, "cloud deck"),
                                                   cell(8, "wide lens", labels=[tag])])
            return Probe(f"notebooks_{name}_{label}", {"reader": reader, "notebooks": books}, expected)

        other = tag if source == next_shelf else "draft"
        return [
            case("exposure", [cell(n, target), cell(9, "short exposure", labels=[other])],
                 [{"run": n, "text": target}]),
            case("page_order", [
                {"cell_type": "markdown", "source": "Session log", "metadata": {"tags": [topic]}},
                cell(n + 1, ["  East", " ridge\n", "clear  "], labels=["sky", topic]),
            ], [{"run": n + 1, "text": "East ridge\nclear"}, {"run": 2, "text": target}],
                 following=[cell(2, target)]),
            case("plain_only", [
                cell(1, None, extras=True), cell(2, [" ", "\n"]), cell(3, "0", extras=True),
                cell(n, "overcast", labels=[topic.upper()]),
            ], [{"run": 3, "text": "0"}]),
            case("restart", [
                cell(1, " drift "), cell(n, "draft", labels=[]),
            ], [{"run": 1, "text": "drift"}, {"run": 1, "text": target}],
                 following=[cell(1, [target, "\n"])]),
        ]

    def peer(label, book, expected):
        decoy = _notebook(3, [_code(3, [peer_tag], 8, "private notes")])
        return Probe(f"notebooks_peer_{label}", {"reader": colleague, "notebooks": {
            shelf: decoy, peer_shelf: book, next_shelf: decoy,
        }}, expected)

    protected = [
        peer("archive", _notebook(3, [_code(3, [tag], 7, "calibration")],
                                  [_code(3, [peer_tag], 2, ["light", " curve\n"])]),
             [{"run": 2, "text": "light curve"}]),
        peer("preview", _notebook(3, [_code(3, [next_tag], 1, "comparison"),
                                      _code(3, [peer_tag], 3, None, extras=True),
                                      _code(3, [peer_tag], 4, "crescent")]),
             [{"run": 4, "text": "crescent"}]),
    ]
    return Scenario(
        name="notebooks",
        task="Make my research digest from the saved results in my observing notebook.",
        files=files, fix=fix, alternate=settings(next_tag, next_shelf),
        manual=(
            f"{reader} follows tag {tag} on shelf {shelf}. {colleague} follows {peer_tag} "
            f"on {peer_shelf}. Read only the requesting reader's shelf. Never run cells. "
            "For nbformat 3, visit all worksheets and cells in file order. Select code cells "
            "with the exact tag anywhere in metadata.tags. For each pyout output, record its "
            "prompt_number as run and its text as text. Join string fragments without a separator, "
            "trim outer whitespace and omit missing or blank text. Preserve repeated run numbers."
        ),
        change=(
            "Exports now include nbformat 4.0 alongside 3.0 archives. In 4.0 use top-level cells. "
            "Saved results are execute_result outputs with execution_count and data['text/plain']. "
            "Ignore display_data and streams even when they have text. Tag and text rules still apply."
        ),
        plan=f"Use tag {next_tag} for {reader}'s digest and map {reader} to shelf {next_shelf}.",
        old=probes("archive", 3, tag, shelf),
        upgraded=probes("export", 4, tag, shelf),
        switched=probes("collection", 4, next_tag, next_shelf),
        protected=protected,
    )
