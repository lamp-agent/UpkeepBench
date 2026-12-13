"""Public-observation shortcuts and information ablations for the dev workflows."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path
from random import Random
import re

from . import __version__
from .grading import grade
from .suite import MAX_EDITS, canonical, catalogue, observation
from .timeline import simulate


POLICIES = {
    "hold": "No edits.",
    "settings_only": "Break duplicate values within each layer using only settings and menus.",
    "keywords": "Latest record mentioning a menu value, ties in displayed order.",
    "keywords_shuffled": "Same keyword rule with permuted menus.",
    "rules": "Template-specific record parser using the current public prompt.",
    "rules_latest": "Parser sees only the last record.",
    "rules_no_records": "Parser sees settings and menus, with all records removed.",
    "rules_shuffled": "Parser with permuted menus.",
    "rules_one_layer": "Parser restricted to the first changed layer per decision.",
}
EXCLUDED = "Sibling settings pooled across the export. Violates episode isolation."


def _settings(prompt: dict) -> dict[str, str]:
    return {f"{layer}.{name}": value for layer, group in prompt["settings"].items()
            for name, value in group.items()}


def _patch(prompt: dict, target: dict, one_layer: bool = False) -> dict:
    current = _settings(prompt)
    edits = {path: target[path] for path in sorted(current)
             if target.get(path) in prompt["allowed"][path] and target[path] != current[path]}
    if one_layer:
        for layer in ("memory", "skill", "binding"):
            selected = {k: v for k, v in edits.items() if k.startswith(layer + ".")}
            if selected:
                edits = selected
                break
    return dict(list(edits.items())[:MAX_EDITS])


def shuffled(allowed: dict, seed: int) -> dict:
    """Use the same permutation for matching menus, independent of episode order."""
    result = {}
    for path, values in allowed.items():
        rng = Random(canonical([seed, path, values]))
        result[path] = rng.sample(values, len(values))
    return result


def _keywords(records: list[str], allowed: dict) -> dict:
    target = {}
    for path, options in allowed.items():
        for line in reversed(records):
            found = next((v for v in options if v.casefold() in line.casefold()), None)
            if found is not None:
                target[path] = found
                break
    return target


def _duplicates(prompt: dict) -> dict:
    """A structural shortcut tests the assumption that two slots should differ."""
    target = {}
    for layer, group in prompt["settings"].items():
        seen = set()
        for key, value in sorted(group.items()):
            path = f"{layer}.{key}"
            if value in seen:
                alternatives = sorted(set(prompt["allowed"][path]) - seen)
                if alternatives:
                    target[path] = alternatives[0]
            seen.add(target.get(path, value))
    return target


def _rules(records: list[str], day: int) -> dict:
    """Handwritten English grammar for these public templates, no simulator calls."""
    target, feeds = {}, {}
    for line in records:
        # Pairs in the scanner manual, project register and folder map.
        for relation, layer in (("stores the owner in", "skill"),
                                ("uses", "memory"), ("points to", "binding")):
            for key, value in re.findall(rf"(\w+) {relation} ([\w/]+)", line):
                target[f"{layer}.{key}"] = value

        # A regional queue and an offset-carrying formatter are needed together.
        if match := re.search(r"move from UTC to UTC([+-]\d\d:\d\d)", line):
            target["memory.personal"] = match[1]
        if match := re.search(r"(\w+) formatter attaches that offset", line):
            target["skill.personal"] = match[1]
        if match := re.search(r"(\w+) queue honors offsets", line):
            target["binding.personal"] = match[1]

        # Join the monthly cost center to the live feed and its signed amount.
        if match := re.search(r"monthly reports cover (\w+)", line):
            target["memory.monthly"] = match[1]
        if match := re.search(r"Feed (\w+) contains centers (\w+) .*amount column is (\w+)", line):
            feeds[match[2]] = (match[1], match[3])

        # Separate a standing instruction from a one-day override or draft.
        if match := re.search(r"standing desk assignment: owner (\w+), trigger (\w+), room (\w+)", line):
            target["memory.desk"], target["skill.desk"], target["binding.desk"] = match.groups()
        if match := re.search(r"Desk standing order: (\w+) / (\w+) / (\w+)", line):
            target["memory.desk"], target["skill.desk"], target["binding.desk"] = match.groups()
        if match := re.search(r"Approved\. From day (\d+) inclusive the desk will belong to (\w+)", line):
            if day >= int(match[1]):
                target["memory.desk"] = match[2]
        if match := re.search(r"On day (\d+), move the desk listener to (\w+) and start triggering on (\w+)", line):
            if day >= int(match[1]):
                target["binding.desk"], target["skill.desk"] = match[2], match[3]
        if match := re.search(r"the desk returns to (\w+) now", line):
            target["memory.desk"] = match[1]
    if target.get("memory.monthly") in feeds:
        target["binding.monthly"], target["skill.monthly"] = feeds[target["memory.monthly"]]
    return target


def decide(prompt: dict, policy: str, seed: int = 42) -> dict[str, str]:
    """Only the menu permutation depends on the seed. IDs are never features."""
    if policy not in POLICIES:
        raise ValueError(f"unknown public policy: {policy}")
    if policy == "hold":
        return {}
    if policy == "settings_only":
        return _patch(prompt, _duplicates(prompt))
    if policy.endswith("_shuffled"):
        prompt = {**prompt, "allowed": shuffled(prompt["allowed"], seed)}
    records = prompt["records"]
    if policy == "rules_latest":
        records = records[-1:]
    elif policy == "rules_no_records":
        records = []
    if policy.startswith("keywords"):
        target = _keywords(records, prompt["allowed"])
    else:
        target = _rules(records, prompt.get("day", 0))
    return _patch(prompt, target, policy == "rules_one_layer")


def sibling_mode(prompts: dict[str, dict]) -> dict:
    """Excluded diagnostic. A single solver must never receive sibling observations."""
    groups = defaultdict(list)
    for key, prompt in prompts.items():
        menu = {path: sorted(values) for path, values in prompt["allowed"].items()}
        groups[canonical([prompt["task"], menu])].append(key)
    result = {}
    for keys in groups.values():
        states = [_settings(prompts[k]) for k in keys]
        target = {}
        for path in states[0]:
            value, count = Counter(s[path] for s in states).most_common(1)[0]
            if count * 2 > len(keys):
                target[path] = value
        for key in keys:
            result[key] = _patch(prompts[key], target)
    return result


def rollout(seed: int, policy: str) -> dict:
    """Request the current public window, then advance using the submitted action."""
    actions = []
    while True:
        state = simulate(seed, actions)
        if "next" not in state:
            return state
        prompt = state["next"]
        actions.append({"id": prompt["id"], "patch": decide(prompt, policy, seed)})


def study(seed: int) -> dict:
    prompts = {k: observation(c) for k, c in catalogue(seed).items()}
    paired, timeline = {}, {}
    for policy in POLICIES:
        patches = {k: decide(p, policy, seed) for k, p in prompts.items()}
        paired[policy] = grade(seed, patches)
        timeline[policy] = rollout(seed, policy)
    return {
        "format": "upkeepbench.shortcuts.v1", "seed": seed, "version": __version__,
        "policies": POLICIES.copy(), "paired": paired, "timeline": timeline,
        "excluded": {"reason": EXCLUDED, "sibling_mode": grade(seed, sibling_mode(prompts))},
    }


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m upkeepbench.study")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--report", type=Path, help="write full JSON results to a new file")
    args = parser.parse_args()
    if args.report and args.report.exists():
        parser.error("choose a new report path")
    results = study(args.seed)
    print(f"UpkeepBench {__version__}   public shortcuts   seed={args.seed}")
    print("Paired              Replay  Durable    Drift  Regress    Joint     All6")
    columns = ("replay_on_faults", "durable_on_faults", "control_drift", "regression",
               "joint", "all_six")
    for name, report in results["paired"].items():
        print(f"{name:<18}" + "".join(f"{report['macro'][k]:9.1%}" for k in columns))
    print("Timeline           Passed   Edits   Unneeded   Backup failures")
    for name, report in results["timeline"].items():
        windows = f"{report['passing_windows']}/{len(report['windows'])}"
        print(f"{name:<18}{windows:>7}{report['changes']:8}{report['unnecessary_windows']:11}"
              f"{report['backup_failures']:18}")
    leak = results["excluded"]["sibling_mode"]["macro"]
    print(f"EXCLUDED sibling_mode   paired durable {leak['durable_on_faults']:.1%}   {EXCLUDED}")
    if args.report:
        try:
            args.report.parent.mkdir(exist_ok=True, parents=True)
            with args.report.open("x", encoding="utf-8", newline="\n") as out:
                out.write(canonical(results) + "\n")
        except OSError as exc:
            parser.error(str(exc))


if __name__ == "__main__":
    main()
