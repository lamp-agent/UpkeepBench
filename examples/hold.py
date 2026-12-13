"""Example solver. Read one independent request, keep all settings unchanged."""
import json
import sys

request = json.loads(sys.stdin.buffer.readline())
print(json.dumps({"id": request["id"], "patch": {}}))
