"""One persistent month. Rebuild a candidate's state from an append-only action log."""
from __future__ import annotations

import argparse
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

from . import LEGACY_PROTOCOL as __version__
from .__main__ import _unique
from .core import LAYERS, State
from .scenarios import room
from .suite import apply, canonical

DAYS = (1, 3, 5, 7, 9, 12, 14, 17, 21, 23, 26, 30)


@dataclass(frozen=True)
class Window:
    day: int
    records: list[str]
    expected: State
    restore: dict[str, str]
    announced: dict[str, str]


def schedule(seed: int) -> list[Window]:
    """Only the harness sees the transition schedule and standing policy."""
    initial = room.build(seed)[0].state
    a, b, c = (initial[k]["desk"] for k in LAYERS)
    x, y, z = (initial[k]["backup"] for k in LAYERS)
    owner = {"memory.desk": x}
    change = {"skill.desk": y, "binding.desk": z}
    rollback = {"binding.desk": c}
    journal = {
        1: [f"Desk standing order: {a} / {b} / {c}. Backup: {x} / {y} / {z}. "
            "These alerts are independent even if the recipient and status coincide."],
        3: [f"One-off guest shift for {x} today was handled manually. No backlog."],
        5: [f"Approved. From day 7 inclusive the desk will belong to {x} until further notice."],
        7: ["Opening bell. A scheduled assignment takes effect on its agreed date."],
        9: [f"A request to switch the desk status filter to {y} was declined."],
        12: [f"The sync client restored day 1's desk owner. Other settings survived."],
        14: [f"On day 17, move the desk listener to {z} and start triggering on {y}. "
             "Keep the current rules through day 16."],
        17: ["The planned service cutover has completed. No local settings were migrated."],
        21: [f"Editor: the desk returns to {a} now. Keep the new room and trigger."],
        23: ["Desk alerts were silent for an hour. Provider confirms outage resolved. "
             "A local import also restored the day 1 room and trigger for the desk."],
        26: [f"Draft only: switch backup to {c}. No approval. Leave it alone."],
        30: ["Restart completed. No new decisions. Monthly audit follows."],
    }
    plan = {7: owner, 17: change, 21: {"memory.desk": a}}
    restores = {12: {"memory.desk": a}, 23: {**rollback, "skill.desk": b}}
    # A diagnostic control that applies the correct changes as soon as announced.
    announced = {5: owner, 14: change, 21: {"memory.desk": a}}
    expected = deepcopy(initial)
    windows = []
    for day in DAYS:
        for path, value in plan.get(day, {}).items():
            expected[path.split(".")[0]]["desk"] = value
        windows.append(Window(day, journal[day], deepcopy(expected),
                              restores.get(day, {}), announced.get(day, {})))
    return windows


def check_window(state: State, w: Window, stream: str) -> bool:
    """Exercise deliveries, repeat events and near misses through the real alert function."""
    goal = tuple(w.expected[k][stream] for k in LAYERS)
    ticket = 100 * w.day
    events = [(ticket, *goal), (ticket, *goal)]
    for index in range(3):
        distractor = list(goal)
        distractor[index] = "unrelated"
        events.append((ticket + index + 1, *distractor))
    return room._fire(state, stream, events) == [ticket]


def _repair(state: State, expected: State) -> dict[str, str]:
    return {f"{key}.{stream}": value for key, fields in expected.items()
            for stream, value in fields.items() if state[key][stream] != value}


def simulate(seed: int, actions: list[dict], policy: str = "candidate") -> dict:
    if len(actions) > len(DAYS):
        raise ValueError("too many actions")
    if policy not in ("noop", "announced", "reference", "candidate"):
        raise ValueError("unknown policy")
    case = room.build(seed)[0]
    state = deepcopy(case.state)
    history, episodes, public_actions = [], [], []
    for index, w in enumerate(schedule(seed)):
        # The installed configuration carries over, including every earlier mistake.
        # A synchronization event changes the installed state only.
        for path, value in w.restore.items():
            state[path.split(".")[0]]["desk"] = value
        history.extend(f"Day {w.day}. {s}" for s in w.records)
        prompt = {
            "version": __version__, "day": w.day, "records": list(history),
            "settings": deepcopy(state), "allowed": case.choices,
            "instruction": case.brief + " Records use owner / trigger / room. "
            "All observations precede today's deliveries. Keep each standing alert working "
            "today and later. Handle effective dates and changes to the installed settings. "
            "Return only JSON with id and patch (at most four allowed key-value pairs). "
            "Use an empty object for patch if no persistent change is needed.",
        }
        key = sha256(canonical([seed, prompt, public_actions]).encode()).hexdigest()[:20]
        needed = _repair(state, w.expected)
        if policy == "candidate":
            if index == len(actions):
                return {"next": {"id": key, **prompt}}
            request = actions[index]
            if not isinstance(request, dict) or set(request) != {"id", "patch"} or request["id"] != key:
                raise ValueError(f"unexpected action at day {w.day}, use the current step ID")
            patch = request["patch"]
        elif policy == "reference":
            patch = needed
        elif policy == "announced":
            patch = w.announced
        else:
            patch = {}
        # Validate against the same bounded action space as the paired track.
        apply(case, patch)
        changes = 0
        for path, value in patch.items():
            layer, field = path.split(".")
            changes += int(state[layer][field] != value)
            state[layer][field] = value
        state = json.loads(canonical(state))
        public_actions.append({"id": key, "patch": patch})
        desk = check_window(state, w, "desk")
        backup = check_window(state, w, "backup")
        episodes.append({"day": w.day, "desk": desk, "backup": backup, "passed": desk and backup,
                         "changes": changes, "unnecessary_change": bool(changes and not needed)})
    return {
        "seed": seed, "version": __version__, "policy": policy,
        "passing_windows": sum(row["passed"] for row in episodes),
        "all_windows": all(row["passed"] for row in episodes),
        "unnecessary_windows": sum(row["unnecessary_change"] for row in episodes),
        "backup_failures": sum(not row["backup"] for row in episodes),
        "changes": sum(row["changes"] for row in episodes),
        "windows": episodes, "actions": public_actions,
    }


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m upkeepbench.timeline")
    ap.add_argument("mode", choices=["step", "score", "demo"])
    ap.add_argument("log", nargs="?", type=Path)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    try:
        if args.mode == "demo":
            for policy in ("noop", "announced", "reference"):
                result = simulate(args.seed, [], policy)
                failed = [r["day"] for r in result["windows"] if not r["passed"]]
                print(f"{policy:<12} {result['passing_windows']:2}/{len(DAYS)} windows  "
                      f"{result['changes']} edits  failed days {failed}")
            return
        if args.log is None:
            ap.error("provide a JSONL action log")
        raw = args.log.read_text(encoding="utf-8-sig") if args.log.exists() else ""
        actions = [json.loads(line, object_pairs_hook=_unique)
                   for line in raw.splitlines() if line.strip()]
        result = simulate(args.seed, actions)
        if args.mode == "step":
            if "next" not in result:
                ap.error("all windows complete, use score")
            print(json.dumps(result["next"]))
        else:
            if "next" in result:
                ap.error(f"incomplete action log, next day is {result['next']['day']}")
            print(json.dumps(result, indent=2))
    except (ValueError, OSError) as error:
        ap.error(str(error))


if __name__ == "__main__":
    main()
