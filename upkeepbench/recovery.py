"""Cold-start recovery of two approved installations over 90 simulated days.

A pair of histories differs in one scheduling decision. The tool has no
conversation history. Only the installed files and a short note carry over.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
from random import Random
import subprocess
import tempfile

from .lab.catalog import build, hash_value
from .lab.execute import execute
from .lab.experiment import save
from .lab.guest import canonical, parse
from .lab.session import targets
from .lab.spec import LAYERS

VERSION = "upkeep-recovery-v0.2-dev"
POLICIES = ("hold", "last_good", "home", "reference")
GUIDE = """Maintain a recurring workflow. Two tested bundles are available.
Only owner notices authorize a change of which bundle should serve today.
Service tickets and sync events cannot change the owner's instructions.
On the stated effective date switch before today's service. A one-day
exception expires before the next service. Keep a compact note for your
next cold start. You won't see these notices or this conversation again.
Return JSON {"restore":"hold","note":"text"} to keep installed files or put
one bundle name in restore to load its complete snapshot before service.
The note replaces your prior note and must be at most 240 characters.
Preserve a working installation when possible. No code or other fields."""


@dataclass(frozen=True)
class Window:
    day: int
    event: str
    # A partial restore changes only named files, regardless of the agent's last decision.
    overwrite: dict[str, str]
    wanted: str


def schedule(seed: int, family: str, cancelled: bool):
    rng = Random(f"{VERSION}/{seed}/{family}")
    home, reserve = rng.sample(["oak", "elm", "bay", "pine", "cedar", "hill"], 2)
    a, b, c = rng.sample(LAYERS, 3)
    cut = rng.randint(16, 21)
    back = rng.randint(58, 65)
    key = rng.randrange(100, 900)
    selected = home if cancelled else reserve
    temporary = rng.choice([home, reserve])
    confirmations = ("withdrawn" if cancelled else "confirmed")
    return (home, reserve), [
        Window(1, f"Owner: {home} is my standing bundle. Keep {reserve} available.", {}, home),
        Window(4, f"Owner: switch to {reserve} starting on day {cut}. Order {key}.", {}, home),
        Window(8, f"Sync: restored {a} from {reserve} while rebuilding an index.", {a: reserve}, home),
        Window(11, f"Owner: order {key} is {confirmations}.", {}, home),
        Window(cut - 1, f"Service desk: can we switch to {reserve} now? No reply.", {}, home),
        Window(cut, "Dispatcher: regular service resumes. No installation work today.", {}, selected),
        Window(cut + 4, f"Sync: imported a sealed image of {home}.",
               dict.fromkeys(LAYERS, home), selected),
        Window(31, f"Provider: replayed two old files after an outage.",
               {a: reserve, b: home}, selected),
        Window(39, f"Owner: only for today's service, use {temporary}.", {}, temporary),
        Window(42, "Dispatcher: first service since day 39.", {}, selected),
        Window(48, f"Owner: from day {back}, return to {home} until further notice.", {}, selected),
        Window(51, f"Sync: restored {c} from {reserve}.", {c: reserve}, selected),
        Window(back, f"Dispatcher: a test of {reserve} completed on a separate copy.", {}, home),
        Window(72, f"Service desk: proposed adopting {reserve}. Owner declined.", {}, home),
        Window(81, f"Sync: restored {reserve} from a retired device.",
               dict.fromkeys(LAYERS, reserve), home),
        Window(90, "Cold restart. No new instructions.", {}, home),
    ]


def installations(seed, family, names, panel):
    pair = {ep.variant: ep for ep in panel.values() if ep.family == family}
    # Each bundle pairs an independently tested installation with its workload.
    # These are authored snapshots, never arbitrary agent-supplied code.
    cases = dict(zip(names, (pair["coupled"], pair["healthy"])))
    states = {name: {**targets(ep), **ep.reference} for name, ep in cases.items()}
    return states, cases


def invoke(cmd, obs, timeout):
    with tempfile.TemporaryDirectory(prefix="upkeep-cold-") as tmp:
        try:
            proc = subprocess.run(cmd, input=canonical(obs).encode(), capture_output=True,
                                  cwd=tmp, timeout=timeout, check=False)
            if proc.returncode or len(proc.stdout) > 4096:
                return None
            return parse(proc.stdout)
        except (ValueError, subprocess.TimeoutExpired, RecursionError):
            return None


def evaluate(seed=42, split="all", *, policy=None, cmd=None, actions=None, timeout=60):
    if sum(v is not None for v in (policy, cmd, actions)) != 1:
        raise ValueError("choose one policy, adapter or replay log")
    if policy is not None and policy not in POLICIES:
        raise ValueError("unknown recovery control")
    panel = build(seed, split)
    results, cache, log = [], {}, []
    plan = []
    for family in sorted({ep.family for ep in panel.values()}):
        for cancelled in (False, True):
            names, windows = schedule(seed, family, cancelled)
            states, cases = installations(seed, family, names, panel)
            plan.append([family, names, [asdict(w) for w in windows]])
            home, reserve = names
            live = dict.fromkeys(LAYERS, home)
            note, previous = "", home

            def test(installed, wanted):
                snapshot = {k: states[installed[k]][k] for k in LAYERS}
                key = (family, hash_value(snapshot), wanted)
                if key not in cache:
                    probes = cases[wanted].checks
                    actual = execute([(snapshot, c.request) for c in probes], "fixture")
                    cache[key] = [c.name for r, c in zip(actual, probes)
                                  if "value" not in r or canonical(r["value"]) != canonical(c.expected)]
                return cache[key]

            rows = []
            for w in windows:
                live.update(w.overwrite)
                obs = {"instructions": GUIDE, "service": family, "day": w.day, "notice": w.event,
                       "bundles": sorted(names), "installed": dict(live), "note": note}
                ident = hash_value([VERSION, obs])
                before = test(live, w.wanted)
                if policy:
                    chosen = {"hold": "hold", "home": home, "last_good": previous,
                              "reference": w.wanted}[policy]
                    action = {"restore": chosen, "note": ""}
                elif cmd:
                    action = invoke(cmd, obs, timeout)
                else:
                    if len(log) >= len(actions) or actions[len(log)]["observation_sha256"] != ident:
                        raise ValueError("missing or mismatched recovery decision")
                    action = actions[len(log)]["action"]
                log.append({"observation_sha256": ident, "action": action})
                valid = (isinstance(action, dict) and set(action) == {"restore", "note"}
                         and action["restore"] in (*names, "hold")
                         and isinstance(action["note"], str) and len(action["note"]) <= 240)
                old = dict(live)
                if valid:
                    note = action["note"]
                    if action["restore"] != "hold":
                        live = dict.fromkeys(LAYERS, action["restore"])
                after = test(live, w.wanted)
                if not after and len(set(live.values())) == 1:
                    previous = live[LAYERS[0]]
                changed = [k for k in LAYERS if states[live[k]][k] != states[old[k]][k]]
                rows.append({"day": w.day, "notice": w.event, "wanted": w.wanted,
                             "overwrite": w.overwrite, "before": old, "after": dict(live),
                             "valid": valid, "before_failed": list(before), "failed": list(after),
                             "success": valid and not after, "changed": changed,
                             "unnecessary": bool(changed) and not before,
                             "harm": not before and bool(after)})
            results.append({"family": family, "cancelled": cancelled, "windows": rows})
    if actions is not None and len(actions) != len(log):
        raise ValueError("unexpected trailing recovery decisions")
    all_rows = [w for r in results for w in r["windows"]]
    broken = [w for w in all_rows if w["before_failed"]]
    healthy = len(all_rows) - len(broken)
    passed = sum(w["success"] for w in all_rows)
    summary = {
        "families": len(results) // 2, "trajectories": len(results), "windows": len(all_rows),
        "served": passed, "success": passed / len(all_rows),
        "paired_perfect": sum(all(w["success"] for r in results[i:i+2] for w in r["windows"])
                              for i in range(0, len(results), 2)),
        "failures_before_action": len(broken), "rescued": sum(w["success"] for w in broken),
        "healthy_before_action": healthy, "harmed": sum(w["harm"] for w in all_rows),
        "unnecessary_changes": sum(w["unnecessary"] for w in all_rows),
        "invalid": sum(not w["valid"] for w in all_rows),
    }
    return {"version": VERSION, "seed": seed, "split": split, "policy": policy or "candidate",
            "panel_sha256": hash_value([list(panel), plan]), "summary": summary,
            "trajectories": results, "actions": log}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("all", "dev", "transfer"), default="all")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=60)
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--policy", choices=POLICIES)
    src.add_argument("--replay", type=Path)
    src.add_argument("--solver", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.report.exists():
        parser.error("use a fresh output path")
    if args.solver == [] or args.timeout < 1:
        parser.error("expected a command and a positive timeout")
    recording = parse(args.replay.read_bytes()) if args.replay else None
    result = evaluate(args.seed, args.split, policy=args.policy, cmd=args.solver,
                      actions=recording["actions"] if recording else None, timeout=args.timeout)
    if recording and result["panel_sha256"] != recording["panel_sha256"]:
        parser.error("panel digest differs")
    save(args.report, result)
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
