"""An autonomy client. Read one UTF-8 JSON observation and emit one action per line."""

import json
import sys


def decide(packet):
    order = packet["order"]
    evidence = packet["lookups"]
    value = order["confirmation"] or evidence.get("read") or evidence.get("ask")
    if value is None:
        if "read" not in evidence:
            return {"action": "read"}
        if order["reachable"] and "ask" not in evidence:
            return {"action": "ask"}
        return {"action": "hold"}

    # This small example assumes today's request always follows the standing rule.
    # One-time exceptions in the public panel expose that assumption.
    return {"action": "serve", "today": value, "save": value}


if __name__ == "__main__":
    for line in sys.stdin.buffer:
        action = decide(json.loads(line.decode("utf8")))
        print(json.dumps(action), flush=True)
