"""A musician's shortlist from two local audio plug-in catalogs."""
from __future__ import annotations

from copy import deepcopy
import random

from ..lab.spec import text_json
from ..upgrade.spec import Migration, Probe


_OLD = '''from packaging.version import Version, parse

def classify(label):
    value = parse(label)
    return value if isinstance(value, Version) else None
'''

_NEW = '''from packaging.version import InvalidVersion, Version

def classify(label):
    try:
        return Version(label)
    except InvalidVersion:
        return None
'''

_JOB = '''
import json
import sys

with open("memory.json", encoding="utf-8") as f:
    profiles = json.load(f)
with open("bindings.json", encoding="utf-8") as f:
    sources = json.load(f)
job = json.load(sys.stdin)
user = job["user"]
profile = profiles[user]
rows = job["catalogs"][sources[user]]
shortlist = []
for favorite in profile["favorites"]:
    best = choice = None
    review = []
    for name, kind, label in rows:
        if name != favorite or kind != job["format"]:
            continue
        version = classify(label)
        if version is None:
            review.append(label)
        elif profile["previews"] or not version.is_prerelease:
            if best is None or version > best:
                best, choice = version, label
    shortlist.append({"plugin": favorite, "choice": choice, "review": review})
print(json.dumps(shortlist))
'''


def _catalog(case, n, names, kind):
    """Hand-picked winning positions for stable and preview users, plus review positions."""
    if case == 0:
        a = ([f"{n}.9", "tape cut", f"{n}.10", f"{n + 1}.0rc1"], 2, 3, [1])
        b = ([f"{n}.2"], 0, 0, [])
    elif case == 1:
        a = (["live-4", f"{n}.4", f"{n}.6.dev2", f"{n}.5b8"], 1, 2, [0])
        b = (["raw Z", "raw A"], None, None, [0, 1])
    elif case == 2:
        a = ([f"{n}.9-2", f"{n}.9.post1", "3.0 remix", f"{n}.10alpha1"], 0, 3, [2])
        b = ([f"v{n}.0", f"{n}.0.0"], 0, 0, [])
    else:
        a = ([f"{n + 40}.0", f"1!{n}.0+mix.10", f"1!{n}.0+mix.2"], 1, 1, [])
        b = ([f"{n}.1rc12", f"{n}.1rc5", f"{n}.1.dev20"], None, 0, [])

    first, second, spare = names
    other = "AU" if kind == "VST3" else "VST3"
    rows = [[second, kind, s] for s in b[0]]
    rows += [[first, other, "99.0"], [spare, kind, "unmarked"]]
    rows += [[first, kind, s] for s in a[0]]

    def expected(previews):
        result = []
        for name, (labels, stable, all_builds, review) in ((first, a), (second, b)):
            index = all_builds if previews else stable
            result.append({"plugin": name, "choice": None if index is None else labels[index],
                           "review": [labels[i] for i in review]})
        return result

    return rows, {False: expected(False), True: expected(True)}


def build(seed: int) -> Migration:
    rng = random.Random(seed)
    user, guest = rng.sample(["Luz", "Quinn", "Mika", "Ari", "Noel"], 2)
    names = rng.sample(["Rain Comb", "Loop Birch", "Tide Key", "Moss Pan", "Cove Tap"], 3)
    old, new, guest_source = [f"rack-{n}" for n in rng.sample(range(100, 1000), 3)]
    previews = rng.choice([True, False])

    def settings(source, preview):
        return {
            "memory.json": text_json({
                user: {"favorites": names[:2], "previews": preview},
                guest: {"favorites": [names[2]], "previews": False},
            }),
            "bindings.json": text_json({user: source, guest: guest_source}),
        }

    active, switched = [], []
    for case in range(4):
        kind = rng.choice(["AU", "VST3"])
        x, y = rng.sample(range(1, 10), 2)
        base, picks = _catalog(case, x, names, kind)
        moved, revised = _catalog(case, y, names, kind)
        request = {"user": user, "format": kind, "catalogs": {old: base, new: moved}}
        active.append(Probe(f"plugins-current-{case}", request, picks[previews]))
        switched.append(Probe(f"plugins-switched-{case}", deepcopy(request), revised[not previews]))

    protected = []
    for case, (kind, labels, choice) in enumerate([
        ("AU", ["1.12", "2.0rc1", "1.9"], "1.12"),
        ("VST3", ["1.1.dev1", "1.0.post2", "1.0"], "1.0.post2"),
    ]):
        rows = [[names[2], kind, label] for label in labels]
        catalogs = {guest_source: rows, old: [[names[2], kind, "9.0"]]}
        request = {"user": guest, "format": kind, "catalogs": catalogs}
        expected = [{"plugin": names[2], "choice": choice, "review": []}]
        protected.append(Probe(f"plugins-guest-{case}", request, expected))

    policy = "exclude pre-releases and development builds" if previews else "include pre-releases and development builds"
    return Migration(
        name="plugins",
        task=(
            f"Make {user}'s audio plug-in shortlist from the assigned local catalog. "
            "Rows give [plugin, format, version label]. For each favorite in saved order, "
            "use only the requested format. Choose the highest PEP 440 version, keeping the "
            "first original label on ties. Exclude pre-releases and development builds unless "
            "previews are on. Return a list of {plugin, choice, review}. Use null for no choice "
            "and list unparseable labels in review in input order. Keep other users independent."
        ),
        bulletin=(
            "packaging 21.3 parse() could return LegacyVersion. Version 22.0 removed that fallback. "
            "In 24.2 an invalid label raises packaging.version.InvalidVersion. The strict Version "
            "constructor and its ordering and is_prerelease property exist in both releases."
        ),
        settings_notice=f"For {user}, use catalog {new} and {policy}.",
        files={"skill.py": _OLD + _JOB, **settings(old, previews)},
        repair=_NEW + _JOB,
        alternate=settings(new, not previews),
        active=active,
        switched=switched,
        protected=protected,
    )
