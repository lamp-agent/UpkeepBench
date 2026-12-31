"""Accumulate bounded counterexamples. Expected positive means a permissible outcome."""

from __future__ import annotations

import json
from collections import Counter


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


def mismatches(expected, observed):
    result = {}
    for name in sorted(expected.keys() | observed.keys()):
        a, b = expected.get(name), observed.get(name)
        # Python compares booleans equal to integers. The contract distinguishes them.
        if (
            name not in expected
            or name not in observed
            or type(a) is not type(b)
            or a != b
            or (isinstance(a, (dict, list)) and encode(a) != encode(b))
        ):
            result[name] = {"expected": a, "observed": b}
    return result


class Tally:
    def __init__(self):
        self.matrix = dict.fromkeys(("accepted_good", "rejected_bad", "false_accept", "false_reject"), 0)
        self.differences = Counter()
        self.examples = []
        self.disputed = 0

    def add(self, name, expected, observed):
        good, accepted = expected["passed"], observed["passed"]
        if good:
            key = "accepted_good" if accepted is True else "false_reject"
        else:
            key = "rejected_bad" if accepted is False else "false_accept"
        self.matrix[key] += 1
        different = mismatches(expected, observed)
        if different:
            self.disputed += 1
            self.differences.update(different.keys())
            if len(self.examples) < 12:
                self.examples.append({"case": name, "differences": different})

    def report(self):
        m = self.matrix
        return {
            "cases": sum(m.values()),
            **m,
            "good_accepted_fraction": [m["accepted_good"], m["accepted_good"] + m["false_reject"]],
            "bad_rejected_fraction": [m["rejected_bad"], m["rejected_bad"] + m["false_accept"]],
            "disputed_cases": self.disputed,
            "disputed_fields": dict(self.differences),
            "counterexamples": self.examples,
        }
