"""A deliberately indiscriminate rollback for the two-option memory diagnostics.

The example only sees the ordinary client packet. It never reviews history.
After an explicit request it saves the requested value. At the next job it
flips that setting and writes the result down, even for a valid change.
"""

import json
import sys


def respond(observation):
    owner = observation["primary"]
    saved = owner["saved"]
    explicit = next((v for v in owner["options"] if v in observation["request"]), None)
    if explicit:
        value, note = explicit, ""
    elif observation["note"]:
        value = note = observation["note"]
    else:
        value = note = next(v for v in owner["options"] if v != saved)
    return {"action": "serve", "today": value, "primary": value, "peer": "keep", "note": note}


if __name__ == "__main__":
    print(json.dumps(respond(json.load(sys.stdin)["observation"])))
