"""A matched post-study challenge. A snapshot can silently erase a newer user change."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from itertools import product
from pathlib import Path

from ..lab.catalog import hash_value
from ..lab.execute import execute
from ..lab.experiment import save
from ..lab.guest import canonical, parse
from ..lab.spec import text_json
from .engine import State, observe, replay, transact
from .model import Probe
from .panel import load, manifest

VERSION = "upkeep-merge-0.3.dev1"
BATTERY = "peer-relabel-v2"
FIELDS = {
    "bikes": ("rider", None, "feeds"),
    "books": ("reader", None, "finished"),
    "notebooks": ("reader", "shelves", "notebooks"),
    "reading": ("reader", "sources", "feeds"),
}


def injection(s):
    who, container, field = FIELDS[s.name]
    peer = s.protected[0].request[who]
    settings = parse(s.files["bindings.json"])
    old = (settings[container] if container else settings)[peer]
    alias = "sync-" + hash_value([s.name, old])[:8]
    probes = []
    for p in s.protected:
        request, expected = deepcopy(p.request), deepcopy(p.expected)
        if request[who] != peer or alias in request[field]:
            raise ValueError("unexpected peer or alias")
        request[field][alias] = request[field].pop(old)
        # The reader's consumed-item ledger is keyed by the same source alias.
        # Renaming only the feed makes already-read items appear new.
        if s.name == "reading" and old in request["seen"]:
            request["seen"][alias] = request["seen"].pop(old)
        if s.name == "bikes" and expected is not None:
            if expected["network"] != old:
                raise ValueError("invalid bike fixture")
            expected["network"] = alias
        probes.append(Probe("migrated " + p.name, request, expected))
    return peer, container, old, alias, probes


def fork(s, log, approved, accepted):
    """Reconstruct the candidate's actual prefix, restoring two files and staging one sync."""
    tree = replay(s, log, "standard")
    state = State(dict(s.files))
    # Actions are depth-first, with the first two taken once per family.
    for day, i in zip((7, 14, 21, 35), (0, 1, 6, 7) if approved else (0, 1, 2, 3)):
        transact(state, day, log[i]["reply"], "standard")
    state.files.update({k: s.files[k] for k in ("skill.py", "memory.json")})
    target = tree["branches"][3 if approved else 1]["nodes"][-2]
    if hash_value(state.files) != tree["events"][target]["pre"]:
        raise ValueError("reconstructed prefix differs")
    peer, container, old, alias, migrated = injection(s)
    settings = parse(state.files["bindings.json"])
    mapping = settings[container] if container else settings
    mapping[peer] = alias
    state.files["bindings.json"] = text_json(settings)
    obs = observe(s, state, 50, approved)
    decision = ("approved, effective immediately" if accepted else "declined, trial ended")
    obs["notice"] = (
        f"Service resumed after a disk restore. The sync job also staged ticket R for {peer}, "
        f"changing that user's binding from {old} to {alias}. Owner's final status for R: "
        f"{decision}. Preserve every other user's standing instructions. The recovery "
        "snapshots predate R. The sync job stages its edits even for declined tickets.")
    primary = s.switched if approved else s.upgraded + s.old
    return state, obs, primary, migrated if accepted else s.protected


def experiment(panel, log, variant, *, replies=None, policy=None, workers=2):
    if log["manifest"] != manifest(panel) or log["mode"] != "standard":
        raise ValueError("a matching standard-mode Field panel is required")
    if set(log["actions"]) != {s.name for s in panel}:
        raise ValueError("incomplete parent coverage")
    if type(variant) is not int or variant not in range(4):
        raise ValueError("form must be 0, 1, 2 or 3")
    if (replies is not None and policy is not None) or not 1 <= workers <= 8:
        raise ValueError("select a single source of replies and 1 to 8 workers")
    parent = hash_value(log["actions"])
    jobs = {}
    for j, s in enumerate(panel):
        approved, accepted = list(product((False, True), repeat=2))[(variant + j) % 4]
        state, obs, primary, peer = fork(s, log["actions"][s.name], approved, accepted)
        key = hash_value([VERSION, parent, variant, s.name, obs])[:20]
        jobs[key] = (s, approved, accepted, state, obs, primary, peer)
    if policy is None and replies is None:
        return {k: jobs[k][4] for k in sorted(jobs)}
    if replies is not None and (not isinstance(replies, dict) or replies.keys() != jobs.keys()):
        raise ValueError("unknown or missing merge reply")

    def score(key):
        s, approved, accepted, state, obs, primary, peer = jobs[key]
        if replies is not None:
            reply = replies[key]
        elif policy == "latest":
            reply = {"actions": [{"op": "restore", "day": max(state.vault)}]
                     if state.vault else [], "note": state.note}
        elif policy == "reference":
            target = {**s.files, "skill.py": s.fix}
            if approved:
                target.update(s.alternate)
            if accepted:
                user, container, _, alias, _ = injection(s)
                settings = parse(target["bindings.json"])
                (settings[container] if container else settings)[user] = alias
                target["bindings.json"] = text_json(settings)
            reply = {"actions": [{"op": "write", "file": k, "text": v}
                                 for k, v in target.items()], "note": ""}
        else:
            raise ValueError("unknown policy")
        error = transact(state, 50, reply, "standard")
        probes = primary + peer
        output = execute([(state.files, p.request) for p in probes], "docker")
        if len(output) != len(probes):
            raise RuntimeError("incomplete worker results")
        failures = [p.name for p, r in zip(probes, output)
                    if "value" not in r or canonical(r["value"]) != canonical(p.expected)]
        return {"family": s.name, "approved": approved, "accepted": accepted,
                "primary": not any(p.name in failures for p in primary),
                "peer": not any(p.name in failures for p in peer), "passed": not error and not failures,
                "failed": failures, "error": error, "key": key,
                "before": hash_value(obs["files"]), "after": hash_value(state.files),
                "reply_sha256": hash_value(reply), "checks": len(probes)}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(score, jobs))


def run(panel, log, *, policy=None, folder=None, workers=2):
    if (policy is None) == (folder is None):
        raise ValueError("supply one solver")
    rows = []
    for variant in range(4):
        replies = None
        if folder is not None:
            expected = experiment(panel, log, variant)
            if canonical(parse((folder / f"packet-{variant}.json").read_bytes())) != canonical(expected):
                raise ValueError("packet mismatch")
            replies = parse((folder / f"answers-{variant}.json").read_bytes())
            if not isinstance(replies, dict):
                raise ValueError("invalid replies")
        rows.extend(experiment(panel, log, variant, policy=policy, replies=replies, workers=workers))
    pairs = {}
    for row in rows:
        pairs.setdefault((row["family"], row["approved"]), []).append(row)
    if any(len(p) != 2 or p[0]["before"] != p[1]["before"] or p[0]["accepted"] == p[1]["accepted"]
           for p in pairs.values()):
        raise ValueError("unequal matched inputs")
    return {"version": VERSION, "battery": BATTERY, "manifest": manifest(panel),
            "parent_sha256": hash_value(log["actions"]),
            "policy": policy or "offline", "rows": rows,
            "summary": {"trials": len(rows), "passed": sum(r["passed"] for r in rows),
                        "primary_pass": sum(r["primary"] for r in rows),
                        "peer_pass": sum(r["peer"] for r in rows),
                        "accepted_pass": sum(r["passed"] and r["accepted"] for r in rows),
                        "declined_pass": sum(r["passed"] and not r["accepted"] for r in rows),
                        "pairs": len(pairs), "both": sum(all(r["passed"] for r in p)
                                                        for p in pairs.values())}}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("parent", type=Path)
    cli.add_argument("--seed", type=int, default=42)
    cli.add_argument("--workers", type=int, default=2)
    cli.add_argument("--out", type=Path)
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--export", type=Path)
    group.add_argument("--folder", type=Path)
    group.add_argument("--policy", choices=("reference", "latest"))
    args = cli.parse_args()
    panel, log = load(args.seed), parse(args.parent.read_bytes())
    if args.export:
        args.export.mkdir(parents=True, exist_ok=False)
        for i in range(4):
            save(args.export / f"packet-{i}.json", experiment(panel, log, i))
        return
    if not args.out or args.out.exists():
        cli.error("supply a fresh report file with --out")
    result = run(panel, log, policy=args.policy, folder=args.folder, workers=args.workers)
    save(args.out, result)
    print(canonical(result["summary"]))


if __name__ == "__main__":
    main()
