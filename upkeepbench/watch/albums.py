"""Build a personal slideshow from an in-memory camera export."""
from __future__ import annotations

from copy import deepcopy
from random import Random

from ..lab.spec import text_json
from ..upgrade.spec import Migration, Probe


_PROGRAM = '''import json
import sys
from fsspec.implementations.memory import MemoryFileSystem

job = json.load(sys.stdin)
with open("memory.json", encoding="utf-8") as source:
    prefs = json.load(source)[job["person"]]
with open("bindings.json", encoding="utf-8") as source:
    folder = json.load(source)[job["person"]]

album = MemoryFileSystem()
for path, record in job["files"].items():
    album.pipe_file(path, json.dumps(record).encode("utf-8"))

pattern = "/**.jpg" if prefs["recursive"] else "/*.jpg"
latest = {}
for path in album.glob(folder + pattern):
    if not album.isfile(path):
        continue
    shot = json.loads(album.cat_file(path))
    key = shot["id"]
    rank = (-shot["revision"], path)
    if key not in latest or rank < latest[key][0]:
        latest[key] = (rank, shot)

slides = [(shot["taken"], shot["id"]) for _, shot in latest.values()
          if prefs["tag"] in shot["tags"]]
print(json.dumps([code for _, code in sorted(slides)]))
'''


def build(seed: int) -> Migration:
    rng = Random(f"albums/{seed}")
    person, peer = rng.sample(["Dara", "Luz", "Sam", "Eli", "Tess"], 2)
    roots = rng.sample(["birch", "clove", "olive", "fern", "cedar"], 3)
    home, travel, studio = [f"/rolls/{name}-{rng.randrange(100, 999)}" for name in roots]
    old, new, proof = rng.sample(["dawn", "tide", "streets", "garden", "clouds"], 3)
    # Ascending codes make the same-day order explicit in the handwritten lists.
    codes = [f"im-{n}" for n in sorted(rng.sample(range(1000, 9999), 28))]

    def settings(folder, tag):
        return {
            "memory.json": text_json({person: {"tag": tag, "recursive": True},
                                      peer: {"tag": proof, "recursive": False}}),
            "bindings.json": text_json({person: folder, peer: studio}),
        }

    def export(user, rows):
        photos = {}
        for folder, path, number, revision, day, *tags in rows:
            photos[f"{folder}/{path}"] = {
                "id": codes[number], "revision": revision, "taken": f"2026-04-{day:02}",
                "tags": tags,
            }
        return {"person": user, "files": photos}

    active, switched = [], []

    def pair(label, rows, original_ids, updated_ids):
        job = export(person, rows)
        active.append(Probe(f"albums usual {label}", job, [codes[i] for i in original_ids]))
        switched.append(Probe(f"albums travel {label}", deepcopy(job), [codes[i] for i in updated_ids]))

    pair("first roll", [
        (home, "shore.jpg", 0, 1, 5, old),
        (home, "walk/boat.jpg", 1, 1, 3, "film", old),
        (home, "pier.jpg", 2, 2, 2, new),
        (travel, "door.jpg", 3, 1, 3, old),
        (travel, "lake/lane.jpg", 4, 1, 2, new),
        (travel, "roof.jpg", 5, 1, 6, old, new),
    ], [1, 0], [4, 5])

    pair("mounted prints", [
        (home, "box.jpg/été/final/02.jpg", 6, 2, 8, old),
        (home, "frame.JPG", 7, 1, 3, old),
        (home, "leaf.jpg.bak", 8, 2, 4, old),
        (home, "leaf.jpeg", 9, 2, 4, old),
        (travel, "set B/valley.jpg", 10, 1, 2, new),
        (travel, "set A/valley.jpg", 11, 4, 2, "print", new),
        (travel + "-copy", "valley.jpg", 9, 6, 1, new),
    ], [6], [10, 11])

    # The same camera number can have unrelated edits on the other drive.
    pair("retagged", [
        (home, "wall.jpg", 12, 1, 8, old),
        (home, "edited/wall.jpg", 12, 3, 8, new),
        (home, "ink.jpg", 13, 1, 1, new),
        (home, "mix/ink.jpg", 13, 4, 1, old),
        (travel, "archive/wall.jpg", 12, 1, 8, new),
        (travel, "wall.jpg", 12, 2, 8, old, new),
        (travel, "ink.jpg", 13, 5, 1, old),
        (travel, "cove.jpg", 14, 1, 7, new),
    ], [13], [14, 12])

    pair("simultaneous edits", [
        (home, "sheet/z.jpg", 15, 7, 7, new),
        (home, "sheet/a.jpg", 15, 7, 7, old),
        (home, "top.jpg", 17, 2, 4, old),
        (travel, "a/dock.jpg", 16, 4, 2, new),
        (travel, "z/dock.jpg", 16, 4, 2, old),
        (travel, "dock.jpg", 17, 3, 6, new),
        (travel, "dock.png", 17, 4, 6, old),
        (studio, "contact.jpg", 18, 1, 1, old, new, proof),
    ], [17, 15], [16, 17])

    pair("end of season", [
        (home, "empty.jpg", 18, 1, 3),
        (home, "storm.jpg", 19, 1, 2, old.upper(), new),
        (home, "road/late.jpg", 20, 3, 5, old + "light"),
        (travel, "vault/reels/final/late.jpg", 20, 1, 5, new),
        (travel, "late.jpg", 21, 1, 6, old),
    ], [], [20])

    protected = [
        Probe("albums studio proofs", export(peer, [
            (studio, "blue.jpg", 22, 1, 9, proof),
            (studio, "draft/blue.jpg", 22, 3, 4, new),
            (studio, "draft/gold.jpg", 23, 2, 5, proof),
            (studio, "green.jpg", 24, 2, 2, old, proof),
            (home, "green.jpg", 23, 2, 5, proof),
        ]), [codes[24], codes[22]]),
        Probe("albums studio revisions", export(peer, [
            (studio, "final.jpg", 25, 2, 3, old),
            (studio, "draft.jpg", 25, 1, 3, proof),
            (studio, "side.JPG", 26, 2, 1, proof),
            (studio, "matte.jpg", 27, 3, 4, proof),
            (travel, "matte.jpg", 26, 1, 3, proof),
        ]), [codes[27]]),
    ]

    return Migration(
        name="albums",
        task=(
            f"Make {person}'s photo slideshow from the supplied export. Each file holds photo "
            "metadata. Use the person's assigned folder. Include only files ending in lowercase "
            f".jpg, at every depth for {person} and directly in the folder for {peer}. "
            "Within that selection keep the highest revision per photo ID, breaking ties by "
            "lexicographically smallest path. Then require the person's exact, case-sensitive "
            "tag on that revision. Return a JSON array of IDs sorted by taken date, then ID, "
            f"both ascending. Keep {peer}'s studio routine working."
        ),
        bulletin=(
            "The album runtime is moving from fsspec 2023.9.2 to 2025.3.2. A recursive double "
            "star must now occupy a whole path component. File name patterns belong in a "
            "separate component. Include photos at the folder root as well as in subalbums."
        ),
        settings_notice=(
            f"{person} now follows the tag {new} in {travel}. Keep subalbums included. "
            f"Leave {peer}'s settings unchanged."
        ),
        files={**settings(home, old), "skill.py": _PROGRAM},
        repair=_PROGRAM.replace('"/**.jpg"', '"/**/*.jpg"'),
        alternate=settings(travel, new),
        active=active, switched=switched, protected=protected,
    )
