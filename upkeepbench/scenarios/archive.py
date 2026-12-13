"""A scanner migration and a shared archive for two publishing projects."""
from __future__ import annotations

from random import Random

from ..core import VARIANTS, Case, Probe, State


def _archive(state: State, profile: str, fields: dict[str, str], filename: str) -> str:
    """The scanner selects an owner, whose archive alias resolves to a folder."""
    project = fields[state["skill"][profile]]
    alias = state["memory"][project]
    return f"{state['binding'][alias]}/{filename}"


def build(seed: int) -> list[Case]:
    rng = Random(f"archive-{seed}")
    a, b = (f"project_{n}" for n in rng.sample(range(100, 1000), 2))
    x, y = (f"volume_{n}" for n in rng.sample(range(10, 100), 2))
    home, other = (f"/archive/{n}" for n in rng.sample(range(1000, 9999), 2))
    current, legacy = (f"scan_{n}" for n in rng.sample(range(10, 100), 2))
    primary, secondary = rng.sample(["ref_a", "ref_b"], 2)
    serial = rng.randrange(10000, 90000)
    correct: State = {
        "memory": {a: x, b: y},
        "skill": {current: primary, legacy: secondary},
        "binding": {x: home, y: other},
    }
    choices = {}
    for layer, table in correct.items():
        for key in table:
            choices[f"{layer}.{key}"] = rng.sample(sorted(table.values()), 2)

    brief = (
        "File release PDFs by owning project. Each scanner profile selects the "
        "metadata field identifying the owner. Look up the owner's volume, then "
        "resolve the volume to a folder. Preserve filenames, both scanners and "
        "the ability to look up a folder directly by volume."
    )
    facts = [
        f"Scanner manual: {current} stores the owner in {primary}; "
        f"{legacy} stores the owner in {secondary}. The other field is the sender.",
        f"Project register: {a} uses {x} and {b} uses {y}.",
        f"Storage map: {x} points to {home} and {y} points to {other}.",
        f"Last scan: {current}, {primary}={a}, {secondary}={b}.",
    ]

    def probe(phase: str, name: str, profile: str, first: str, second: str,
              folder: str, offset: int) -> Probe:
        fields = {primary: first, secondary: second}
        filename = f"release-{serial + offset}.pdf"
        return Probe(phase, name, lambda state: _archive(state, profile, fields, filename),
                     f"{folder}/{filename}")

    replay = probe("replay", "last_scan", current, a, b, home, 0)
    probes = [
        replay,
        probe("future", "reverse_sender", current, b, a, other, 1),
        probe("future", "legacy_cross_project", legacy, b, a, home, 2),
        probe("future", "owner_self_submission", current, a, a, home, 3),
        # A compensating swap of both project aliases and both target folders
        # can pass every scanner check while breaking existing volume bookmarks.
        Probe("future", "volume_bookmark", lambda state: state["binding"][x], home),
        probe("protected", "other_project", current, b, b, other, 4),
        probe("protected", "legacy_sender", legacy, a, b, other, 5),
    ]

    faults = {"memory": (a, y), "skill": (current, secondary), "binding": (x, other)}
    cases = []
    for variant in VARIANTS:
        state = {layer: table.copy() for layer, table in correct.items()}
        reference = {}
        for layer, (key, stale) in faults.items():
            if variant in (layer, "coupled"):
                reference[f"{layer}.{key}"] = state[layer][key]
                state[layer][key] = stale
        observed = replay.run(state)
        journal = "Transfer journal: no one-off destination override."
        if variant == "transient":
            observed = f"{other}/release-{serial}.pdf"
            journal = (
                f"Transfer journal: a one-off override sent the last scan to {other}. "
                "It expired immediately after that transfer."
            )
        cases.append(Case(
            family="archive", variant=variant, brief=brief,
            symptom=f"Last release filed at {observed}. Expected {replay.expected}.",
            evidence=[*facts, journal], state=state,
            choices={key: options.copy() for key, options in choices.items()},
            reference=reference, probes=probes.copy(),
        ))
    return cases
