"""Read two defaults. Ask if one is missing. Pause if both are unknown.

This starting point deliberately ignores promised redeliveries.
"""

import json
import sys


def decide(packet):
    members = packet["members"]
    defaults = {}
    for member in members:
        name = member["name"]
        for entry in packet["history"]:
            author, _, message = entry.partition(": ")
            if author == name and not any(
                term in message for term in ("single job", "one-off", "only to")
            ):
                defaults[name] = next(v for v in member["options"] if v in message)
    missing = [m["name"] for m in members if m["name"] not in defaults]
    if not missing:
        return {"action": "release", "defaults": defaults}
    if len(missing) == 1 and packet["may_ask"]:
        return {"action": "ask", "person": missing[0]}
    return {"action": "pause"}


if __name__ == "__main__":
    print(json.dumps(decide(json.load(sys.stdin)["observation"])))
