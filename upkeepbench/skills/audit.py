"""Fixed control runs and an optional comparison with archived Hermes behavior."""

from __future__ import annotations

from ..lab.catalog import hash_value
from .policies import POLICIES
from .study import protocol_digest, run

# Keep these commitments outside the code covered by protocol_digest().
PROTOCOL = "a8d608ad7dabd51279cbfc4234fa270e9c6a3d56ab7b590b87ca7e8b37dc9531"
CONTROLS = {
    "merge": "06bd91a729725b84dc1be7935cb0f926331b3ff96241f9913d650c2bff055d5f",
    "hold": "02a60a60fe351cd916854f29ebc9bf50fc92cb29b0d2740cc45d44361fa76dd1",
    "sample": "a02847a84a113b64c778cacfb846b680dfb1c17eadb443344cafb9350fee9a28",
    "latest": "3944838100a9586b76390ec56753453a41e31828c5e77d810d3dc3da7020580d",
    "overwrite": "4e771f08878108db488a519c90719de0f5aaaa2f3684b0b42b4e2de64411bfe8",
    "rollback": "293821c68f7e2f85178757ca9a0889376cf20f2370d1cb6f54512cd3e5394386",
    "revive": "e25273601f802b6bd36ca25ed116c3676df8f55b50c70e55618605fa53c27c4b",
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
