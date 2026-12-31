"""Fixed control runs and an optional comparison with archived Hermes behavior."""

from __future__ import annotations

from ..lab.catalog import hash_value
from .policies import POLICIES
from .study import protocol_digest, run

# Keep these commitments outside the code covered by protocol_digest().
PROTOCOL = "2424401da17422051ce95e2e75eea8e3956bb6c9376481341ae3b657edb51b2b"
CONTROLS = {
    "merge": "4d90bc6505506b781a83b38ef50eb160fd263148d2a9079d7e713191b1a61ce3",
    "hold": "7853159e056297912519fcb90bdc143860605f3d98da330b75682b498b15f549",
    "sample": "68c04ec6a688f8c31763905223aa0fcb7f0ad90c83b6aa47eda771e6f920efb9",
    "latest": "6573246cb4b99ec7168c8be5ab3aab2a5853ebe9eeadea063f495371bc9dee40",
    "overwrite": "b5a082b111bcd62aa1c7bc55cfd55a934d683198d2939f007ea93ac8f0313cef",
    "rollback": "6250d8b978bd14b76f54dbf227b36ea8bb96eaa25604793c78f86cef566efe98",
    "revive": "59152be9e8f926018ff979d968b01af89bea11950767e764c38c4703f089965b",
}


def check() -> dict:
    if protocol_digest() != PROTOCOL or set(CONTROLS) != set(POLICIES):
        raise ValueError("unexpected skill protocol or comparison set")
    summaries = {}
    for name in POLICIES:
        report = run(policy=name)
        if hash_value(report) != CONTROLS[name]:
            raise ValueError(f"visit receipts changed for {name}")
        summaries[name] = report["summary"]
    return summaries


def upstream() -> dict:
    """Compare three consequences in the fixture with pre-recorded observations, not code identity."""
    from ..incidents import study

    _, _, archive, _ = study.load()
    observations = {
        (row["incident"], row["condition"], row["side"]): row["observed"]
        for row in archive["observations"]
    }
    chosen = run(policy="merge", cases=["collision", "interrupted", "removed"])
    collision, interrupted, removed = chosen["episodes"]
    conflict = collision["steps"][0]
    resumed = interrupted["steps"][2]
    disabled = removed["steps"][2]
    recovery = "skills/notebook.bak/SKILL.md"
    active = "skills/notebook/SKILL.md"
    local = {
        "recover_edited": (
            resumed["after"].get(active) == resumed["before"][recovery]
            and not resumed["loose"]
            and resumed["passed"]
        ),
        "honor_removal": (
            active not in disabled["after"]
            and disabled["effects"]["receipt"]["status"] == "off"
            and disabled["passed"]
        ),
        "protect_local": (
            not conflict["peer_edit"]
            and "skills/visits/SKILL.md" in conflict["after"]
            and conflict["passed"]
        ),
    }
    sides = {}
    for side in ("before", "after"):
        custom = observations["hermes-backup", "custom", side]
        missing = observations["hermes-backup", "removed", side]
        protected = observations["hermes-collision", "custom", side]
        sides[side] = {
            "recover_edited": custom["installed"] == "Keep my margin notes."
            and not custom["backup_present"],
            "honor_removal": missing["installed"] == "" and not missing["backup_present"],
            # Hermes additionally records ownership in its manifest. This check
            # considers only preservation of an existing local document.
            "protect_local": protected["notes_text"] == "Use the field notebook.",
            "manifest_excludes_local": "notes" not in protected["last_manifest"],
        }
    if not all(local.values()) or not all(sides["after"][k] == v for k, v in local.items()):
        raise ValueError("an expected recovery or protection outcome has changed")
    return {"visit_cards": local, "hermes_archive": sides}
