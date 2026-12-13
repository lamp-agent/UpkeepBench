"""Minimal interactive Lab adapter. No changes, one action per job."""
import json
import sys

job = json.load(sys.stdin.buffer)
print(json.dumps({"op": "hold"}))
