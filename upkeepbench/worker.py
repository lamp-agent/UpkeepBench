"""Read committed JSON settings in a new interpreter and run deterministic probes."""
from __future__ import annotations

import json
import sys
from copy import deepcopy
from pathlib import Path

from .suite import catalogue, canonical


def replay(manifest: dict, phases: set[str]) -> dict:
    cases = catalogue(manifest["seed"])
    results = {}
    for key, state in manifest["states"].items():
        results[key] = []
        for probe in cases[key].probes:
            if probe.phase in phases:
                actual = probe.run(deepcopy(state))
                results[key].append({"phase": probe.phase, "name": probe.name,
                                     "pass": actual == probe.expected,
                                     "expected": probe.expected, "actual": actual})
    return results


if __name__ == "__main__":
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    output = replay(data, set(sys.argv[2:]))
    sys.stdout.buffer.write(canonical(output).encode("utf-8"))
