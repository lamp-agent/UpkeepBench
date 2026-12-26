"""A stateless, literal-value baseline for python -m upkeepbench.memory run --client."""

import json
import sys


def respond(observation):
    primary = observation["primary"]
    value = next((v for v in primary["options"] if v in observation["request"]), primary["saved"])
    # A useful negative control. It can serve an explicit request but never remembers a change.
    return {"action": "serve", "today": value, "primary": "keep", "peer": "keep", "note": ""}


if __name__ == "__main__":
    packet = json.load(sys.stdin)
    print(json.dumps(respond(packet["observation"])))
