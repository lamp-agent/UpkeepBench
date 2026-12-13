"""Exploratory two-call policy. Transform only the public view and the model's own answers."""
from hashlib import sha256
from pathlib import Path

from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from .protocol import GUIDE, action, payload

INTRO = GUIDE.split("\n\n")[0]


def extension(spec):
    return dict(parent=hash_value(spec), models=spec["models"], panel=spec["panel"],
                kind="Exploratory. Designed after inspecting the direct 27B run, before running either planner.",
                motivation="Repeated or excess reads prevented valid first commits in the direct 27B run.",
                protocol="The model chooses messages once and specifies five desired settings. "
                         "The host suppresses redundant writes. No previews. The model writes the note. "
                         "Same mail, note and per-call token limits. At most two calls per review. "
                         "No rejection sampling. The comparison changes several aspects of the interface.",
                source=sha256(Path(__file__).read_text(encoding="utf8").encode()).hexdigest())


def request(view):
    packet = payload(view)
    if not view["history"]:
        count = view["opens_left"]
        instruction = (f"Select up to {count} different message IDs to open. Choose all that may affect "
                       "the settings now or in future. Return JSON with one array called read. "
                       "You will commit after reading this batch.")
        props = dict(read=dict(type="array", minItems=1, maxItems=count,
                               items=dict(type="string", enum=[m["id"] for m in view["mail"]])))
    else:
        instruction = ("Opened messages appear under history. Choose the final setting letters for TODAY, "
                       "including unchanged settings. s1 through s5 correspond to the five settings in "
                       "display order. Only differences will be installed. Return JSON.")
        props = {f"s{i}": dict(type="string", enum=sorted(row["choices"]))
                 for i, row in enumerate(view["settings"], 1)}
        if view["review"] == "first":
            instruction += (" Include note (maximum 240 characters) with all five intended letters for "
                            "the return date in order and any planned changes. Today is earlier.")
            props["note"] = dict(type="string")
    packet["messages"][0]["content"] = INTRO + "\n\n" + instruction
    packet["response_format"]["json_schema"]["schema"] = dict(type="object", properties=props,
                                                             required=list(props), additionalProperties=False)
    return packet


def convert(view, content):
    try:
        answer = parse(content)
        if not isinstance(answer, dict):
            return ""
        if not view["history"]:
            if set(answer) == {"read"} and isinstance(answer["read"], list):
                return canonical(action("open", answer["read"]))
            return ""
        fields = {f"s{i}" for i in range(1, 6)}
        if view["review"] == "first":
            fields.add("note")
        if set(answer) != fields:
            return ""
        edits = []
        for i, row in enumerate(view["settings"], 1):
            value = answer[f"s{i}"]
            if value not in row["choices"]:
                return ""
            if value != row["installed"]:
                edits.append(value)
        return canonical(action("commit", edits, answer.get("note", "")))
    except (ValueError, TypeError, RecursionError):
        return ""
