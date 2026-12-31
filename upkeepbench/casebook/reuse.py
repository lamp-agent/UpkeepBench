"""Document reuse across downstream experiments without pooling their outcome counts."""

from __future__ import annotations

from pathlib import Path

from ..environment import evidence as environment
from ..followup import source
from ..lab.catalog import hash_value
from ..lab.guest import parse
from ..memory import study as memory
from ..memory.clarify import archive as clarify
from ..memory.impact import evidence as impact
from ..memory.variation import archive as variation
from ..memory.variation import ledger
from ..native.agents_sdk import study as sdk
from ..native.hermes import study as hermes
from ..native.nanobot import study as native
from ..native.openclaw import study as claw
from .events import require, revision
from .software import archive

MEMORY = "memory-v0.12"


def _workflows(origins):
    """Link two authored services to their repeated decisions and field interventions."""
    path = MEMORY + "/variation"
    ordinary = archive(path + "/design")
    cross = archive(path + "/cross/design")
    require(ordinary["earlier_collection"] == clarify.RECEIPT, "wrong Clarify collection")
    require(
        hash_value(ordinary) == archive(path + "/results")["protocol"] == cross["parent"],
        "ordinary and speaker experiments have different parents",
    )
    require(hash_value(cross) == archive(path + "/cross/results")["protocol"], "speaker plan differs")
    programs = {s["id"]: set() for s in origins["services"]}
    actor = next(iter(origins["decisions"]))
    cohort = {
        "origin": actor,
        "repeat": cross["repeats"][0],
        "service": "all",
        "cell": "all",
        "case": None,
    }
    fields = set()
    for seed in source.starts(origins, cohort):
        programs[seed["service"]].add(seed["batch"])
        fields.add(seed["key"])
    batches = {program: len(keys) for program, keys in programs.items()}
    per_repeat = sum(batches.values()) * len(cross["cells"])
    episodes = per_repeat * len(cross["repeats"])
    require(episodes == cross["episodes_per_controller"], "speaker experiment denominator differs")
    require(
        all(len(data) == episodes for data in origins["decisions"].values()), "missing actor decisions"
    )
    require(len(fields) == 2 * per_repeat, "missing paired field intervention")
    return {
        "variation_worlds_per_arm": {
            name: panel["worlds"] for name, panel in ordinary["panels"].items()
        },
        "speaker_batches_per_service": batches,
        "speaker_wording_combinations": len(cross["cells"]),
        "speaker_repeats": len(cross["repeats"]),
        "speaker_episodes_per_controller": episodes,
        "followup_fields_per_controller_per_repeat": len(fields),
        "independent_source_count": None,
    }


def _older_matches(path, transitions, parent, seen):
    """A record added relative to its parent may already occur in an earlier archive."""
    matches = []
    prefix = "new/" if parent is not None else ""
    source = f"studies/{path}/storage.json#/{prefix}transitions/"
    for key, row in sorted(transitions.items()):
        digest = hash_value(row)
        if key not in seen:
            seen[key] = (source, digest)
            continue
        earlier, original = seen[key]
        require(digest == original, "same storage key has conflicting evidence")
        if key not in parent["transitions"]:
            matches.append(
                {
                    "key": key,
                    "first_record": earlier + key,
                    "later_record": source + key,
                }
            )
    return matches


def _transitions():
    """Compare transaction keys only within the same storage protocol."""
    outputs = {}
    parent = None
    seen = {}
    for suffix, receipt in [
        ("", memory.RECEIPT),
        ("/clarify", clarify.RECEIPT),
        ("/variation", variation.RECEIPT),
        ("/variation/cross", variation.SPEAKER_RECEIPT),
    ]:
        path = MEMORY + suffix
        results = archive(path + "/results")
        require(hash_value(results) == receipt, f"{path}: different study results")
        store = archive(path + "/storage")
        shared = None
        if parent is not None:
            shared = len(store["reused"])
            store = ledger.restore(store, parent)
        digest = results["storage_digest" if suffix else "storage"]
        require(hash_value(store) == digest, f"{path}: different storage records")
        require(len(store["transitions"]) == results["transitions"], "transition count mismatch")
        outputs["studies/" + path] = {
            "transitions": results["transitions"],
            "from_immediate_parent": shared,
            "results_digest": receipt,
        }
        if suffix:
            outputs["studies/" + path]["also_in_earlier_but_not_parent"] = _older_matches(
                path, store["transitions"], parent, seen
            )
            parent = store
        del store
    origins = source.load()
    require(origins["source"] == variation.SPEAKER_RECEIPT, "follow-up linked to another source")
    require(origins["transitions"] == results["transitions"], "follow-up transition count mismatch")
    return {
        "storage": outputs,
        "shared_services": _workflows(origins),
        "unique_transition_keys_in_clarify_and_both_variations": len(seen),
        "followup": {
            "decision_index": "upkeepbench/followup/origins.json",
            "derived_from": "studies/memory-v0.12/variation/cross",
            "later_storage": "local_sqlite",
        },
    }


def _nanobot(event, design, later):
    files = design["incidents"]["nano-memory"]["files"]
    backend = archive(MEMORY + "/design")["backend"]
    commits = {side: event[side]["commit"] for side in ("before", "after")}
    require(backend["incident"] == "nano-memory" and backend["commits"] == commits, "different backend")
    require(backend["sources"] == hash_value(files), "different memory source lock")
    original = {commits[side]: files[side] for side in commits}
    pinned = later["adapted"]["nano-memory"]["files"]
    observed, _ = impact.published()
    ids = set(observed["revisions"])
    require({*original, event["later"]["commit"]} <= ids, "impact lost a shared revision")
    records = []
    for sha, entry in sorted(observed["revisions"].items()):
        origin = entry["origin"]
        require(origin["revision"] == sha, "impact revision mismatch")
        require(origin["files"] == original.get(sha, pinned), "impact source inventory changed")
        records.append(
            {
                **revision(event["repo"], sha),
                "file_inventory_digest": hash_value(origin["files"]),
                "workspaces": len(entry["reads"]),
                "record": f"studies/{MEMORY}/impact/observations.json#/revisions/{sha}",
            }
        )

    return {
        **_transitions(),
        "impact": {
            "revisions": records,
            "distinct_file_inventories": len({row["file_inventory_digest"] for row in records}),
        },
    }


def _filing(events):
    # Replaying a shared decision through a different agent loop changes the runtime,
    # while the task, control and branching points remain the same.
    base = native.review()
    sessions = hermes.review()
    openclaw = claw.review()
    agents = sdk.review()
    controls = {}
    for name, original in sorted(base.items()):
        for replay in (openclaw[name], agents[name]):
            require(replay["source_digest"] == hash_value(original), "different filing source")
            require(set(replay["paths"]) == set(original["paths"]), "different filing branches")
        # Hermes runs the same control itself. It does not import the Nanobot tape.
        session = sessions[name]
        require(session["replay"] is None, "expected a scripted Hermes control")
        for key in ("provider", "turns", "paths"):
            require(hash_value(session[key]) == hash_value(original[key]), f"Hermes {key} differ")
        controls[name] = {
            "openings": len(original["openings"]),
            "paths": sorted(original["paths"]),
            "turns": len(original["turns"]),
            "source_digest": hash_value(original),
        }

    require(
        native.assets.COMMIT == events["nano-memory"]["after"]["commit"], "different Nanobot release"
    )
    require(hermes.assets.COMMIT == events["hermes-cron"]["after"]["commit"], "different Hermes release")
    manifest = parse(Path("upkeepbench/native/openclaw/sources.json").read_bytes())
    commit = manifest["commit"]
    targets = [name for name in events if name.startswith("claw-")]
    require(all(events[n]["later"]["commit"] == commit for n in targets), "different OpenClaw commit")
    versions = {run["runtime"]["versions"]["openai-agents"] for run in agents.values()}
    require(len(versions) == 1, "mixed SDK versions")
    version = versions.pop()
    link = f"https://pypi.org/project/openai-agents/{version}/"
    require(link in Path("docs/AGENTS-SDK.md").read_text(encoding="utf8"), "missing SDK source")

    return {
        "design": "studies/native-v0.15/DESIGN.md",
        "controls": controls,
        "runners": {
            "nanobot": {
                **events["nano-memory"]["after"],
                "role": "control_decisions",
                "record": "upkeepbench/native/nanobot/calibration.json",
                "digest": native.CALIBRATION,
            },
            "openclaw": {
                **revision(events["claw-keyword-recall"]["repo"], commit),
                "role": "replay_nanobot_decisions",
                "record": "upkeepbench/native/openclaw/calibration.json",
                "digest": claw.CALIBRATION,
            },
            "hermes": {
                **events["hermes-cron"]["after"],
                "role": "same_control_program",
                "record": "upkeepbench/native/hermes/calibration.json",
                "digest": hermes.CALIBRATION,
            },
            "agents_sdk": {
                "release": f"openai-agents=={version}",
                "url": link,
                "commit": None,
                "role": "replay_nanobot_decisions",
                "record": "upkeepbench/native/agents_sdk/calibration.json",
                "digest": sdk.CALIBRATION,
            },
        },
    }


def _originals(events, name, keys):
    return {
        key: events[name]["conditions"][key.split("/")[0]]["observations"][key.split("/")[1]]
        for key in sorted(keys)
    }


def _services():
    existing = {r["source"]["app"] for r in archive("continuity-v0.7/executions")}
    released = archive("dispatch-v0.8/design")["panel"]["services"]
    rerun = {r["source"]["app"] for r in archive("dispatch-v0.8/ledger")}
    require(existing <= rerun == set(released), "dispatch service lineage changed")
    return {
        "continuity_and_dispatch": sorted(existing),
        "dispatch_only": sorted(rerun - existing),
    }


def crosswalk(events, design, later):
    env = {
        "nano-restart": _originals(events, "nano-restart", environment.TIMERS),
        "claw-session-sync": _originals(events, "claw-session-sync", environment.PLANS),
    }
    require(environment.verify_upstream() == sum(map(len, env.values())), "environment inputs changed")
    skills = {
        name: _originals(
            events, name, [f"{case}/{side}" for case in cases for side in ("before", "after")]
        )
        for name, cases in (("hermes-backup", ("custom", "removed")), ("hermes-collision", ("custom",)))
    }
    return {
        "nano-memory": _nanobot(events["nano-memory"], design, later),
        "invoice_filing": _filing(events),
        "environment": {"inputs": env, "comparison": "upkeepbench/environment/evidence.py"},
        "skills": {"reference_only": skills, "comparison": "upkeepbench/skills/audit.py"},
        "synthetic_services": _services(),
    }
