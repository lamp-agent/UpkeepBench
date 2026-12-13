"""Trusted one-shot Field adapter that leaves the installation untouched."""
import json
import sys

observation = json.load(sys.stdin.buffer)
print(json.dumps({"actions": [], "note": observation["note"]}))
