"""Deliberately template-specific recovery policy using only one public observation."""
import json
import re
import sys


def decide(obs, remember=True):
    event = obs["notice"]
    day = obs["day"]
    state = json.loads(obs["note"]) if remember and obs["note"] else {}
    if match := re.search(r"Owner: (\w+) is my standing bundle", event):
        state["active"] = match[1]
    if match := re.search(r"Owner: switch to (\w+) starting on day (\d+). Order (\d+)", event):
        state["next"] = [int(match[2]), match[1], match[3]]
    if match := re.search(r"Owner: order (\d+) is withdrawn", event):
        if "next" in state and state["next"][2] == match[1]:
            state.pop("next")
    if match := re.search(r"Owner: from day (\d+), return to (\w+)", event):
        state["next"] = [int(match[1]), match[2], None]
    if "next" in state and state["next"][0] <= day:
        state["active"] = state.pop("next")[1]
    chosen = state.get("active", "hold")
    if match := re.search(r"Owner: only for today's service, use (\w+)", event):
        chosen = match[1]
    if set(obs["installed"].values()) == {chosen}:
        chosen = "hold"
    return {"restore": chosen, "note": json.dumps(state, sort_keys=True) if remember else ""}


if __name__ == "__main__":
    print(json.dumps(decide(json.load(sys.stdin.buffer), "--forget" not in sys.argv)))
