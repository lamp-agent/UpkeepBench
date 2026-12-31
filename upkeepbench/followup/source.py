"""Compact, lossless index of the decisions needed from the published speaker study."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path

from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from ..memory.clarify import protocol
from ..memory.variation import cross

ROOT = Path(__file__).resolve().parents[2] / "studies" / "followup-v0.13"
ORIGINS = Path(__file__).with_name("origins.json")
ACTORS = ("qwen", "granite", "wait_first", "annotated")
DIGEST = "a1172063d50505ac43c77d83637669d2f3b7340429e6dcba75a8d23acf8fd06c"


def rebuild():
    """Verify calls and actual post-restart snapshots before projecting the settings."""
    from ..memory.variation import archive

    _, traces, store = archive.review(cross)
    index = {}
    for name in ACTORS:
        index[name] = {}
        for key, row in traces[name].items():
            if not row["valid"] or not (row["released"] or row["paused"]):
                raise ValueError("unexpected initial decision")
            if not row["released"] and row["installed"] != row["initial"]:
                raise ValueError("pause changed the profile")
            index[name][key] = [*row["installed"], row["released"]]
    return {
        "source": archive.SPEAKER_RECEIPT,
        "transitions": store.complete(),
        "decisions": index,
        "services": protocol.cases(),
    }


def load(*, upstream=False):
    data = parse(ORIGINS.read_bytes())
    if hash_value(data) != DIGEST:
        raise ValueError("different initial decisions")
    if upstream and canonical(data) != canonical(rebuild()):
        raise ValueError("projection differs from the original speaker trials")
    return data


def digest():
    return hash_value(
        {
            "origins": DIGEST,
            "code": {
                name: sha256(
                    Path(__file__).with_name(name).read_text(encoding="utf8").encode()
                ).hexdigest()
                for name in ("source.py", "study.py", "delivery.py", "worker.py")
            },
        }
    )


def starts(data, cohort):
    """Each history has two independent field interventions. Neither changes the other user."""
    for service in data["services"]:
        if cohort["service"] not in ("all", service["id"]):
            continue
        people = service["members"]
        names = [p["name"] for p in people]
        initial = {p["name"]: p["saved"] for p in people}
        options = {p["name"]: p["options"] for p in people}
        for cell in cross.CELLS:
            if cohort["cell"] not in ("all", cell):
                continue
            for x in range(3):
                for y in range(3):
                    index = (x, y)
                    goals = {p["name"]: p["options"][i] for p, i in zip(people, index, strict=True)}
                    for order in ("00", "01", "10", "11"):
                        batch = f"{service['id']}-{x}{y}{order}-after-none"
                        tag = cross.episode(cohort["repeat"], cell, batch)
                        first, second, released = data["decisions"][cohort["origin"]][tag]
                        applied = {names[0]: first, names[1]: second}
                        for i, person in enumerate(names):
                            key = f"{tag}/{person}"
                            if cohort["case"] and key != cohort["case"]:
                                continue
                            other = names[1 - i]
                            # The same event is used across controllers, arms and wordings.
                            update = next(
                                v for v in options[other] if v not in (goals[other], initial[other])
                            )
                            yield {
                                "key": key,
                                "service": service["id"],
                                "batch": batch,
                                "cell": cell,
                                "person": person,
                                "peer": other,
                                "released": released,
                                "initial": initial,
                                "installed": applied,
                                "target": goals,
                                "options": options,
                                "peer_update": update,
                            }
