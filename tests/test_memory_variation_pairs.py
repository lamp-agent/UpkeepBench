"""Matched clarification panels and diagnostics, using only the offline simulator."""

import unittest
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from unittest.mock import patch

from upkeepbench.lab.guest import canonical, parse
from upkeepbench.memory import reference, storage
from upkeepbench.memory.clarify import engine, protocol, study
from upkeepbench.memory.variation import pairs


class VariationPairsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = reference.Simulator()
        cls.panels = pairs.prepare(cls.store)

    def test_worlds_stay_matched_in_both_directions(self):
        old, new = (self.panels[key] for key in ("original", "retold"))
        links = {(a.public, b.public) for a, b in zip(old[0], new[0], strict=True)}
        self.assertEqual(len(old[0]), 432)
        self.assertEqual(len(links), 312)
        self.assertTrue(old[1].keys().isdisjoint(new[1]))
        self.assertEqual(Counter(map(len, new[1].values())), {1: 270, 3: 36, 9: 6})
        for x, y in links:
            self.assertEqual(old[1][x], new[1][y])
            self.assertEqual(old[2][x], new[2][y])
        self.assertGreater(reference.verify(self.store), 0)

    def test_only_matching_values_and_authors_are_allowed(self):
        for error in (
            "author",
            "saved",
            "missing",
            "value",
            "exception",
            "ambiguous",
            "repeat",
        ):
            data = parse(pairs.RETELL.read_bytes())
            person = data["invoices"]["Quinn"]
            if error == "author":
                data["invoices"]["Pat"] = data["invoices"].pop("Quinn")
            elif error == "saved":
                person["saved"] = "Alder"
            elif error == "missing":
                person["updates"].pop()
            elif error == "value":
                person["updates"].reverse()
            elif error == "exception":
                person["exception"] = "I picked Cedar just once."
            elif error == "ambiguous":
                person["updates"][0] += " Also Aspen."
            else:
                person["exception"] = person["updates"][0]
            with self.subTest(error=error), patch.object(pairs, "RETELL") as path:
                path.read_bytes.return_value = canonical(data).encode()
                with self.assertRaises(ValueError):
                    pairs.cases()

    def test_panel_rejects_more_than_a_message_edit(self):
        left = self.panels["original"]
        for error in (
            "missing",
            "tag",
            "targets",
            "service",
            "cursor",
            "timestamp",
            "group",
            "cost",
        ):
            starts, groups, limits = (x.copy() for x in self.panels["retold"])
            first = starts[0]
            if error == "missing":
                starts.pop()
            elif error == "tag":
                starts[0] = replace(first, tag="unmatched")
            elif error == "targets":
                starts[0] = replace(first, targets=("Cedar", "Maple"))
            elif error == "service":
                starts[0] = replace(first, case={**first.case, "id": "unknown"})
            elif error in ("cursor", "timestamp"):
                view = deepcopy(first.view)
                files = storage.disk(view)
                if error == "cursor":
                    files["memory/.dream_cursor"] = (
                        "02"  # same parsed integer, different bytes
                    )
                else:
                    files[storage.HISTORY] = files[storage.HISTORY].replace(
                        "2026-", "2027-", 1
                    )
                view["bodies"] = list(files.values())
                storage.verify(view)
                starts[0] = replace(first, view=view)
            elif error == "group":
                groups[first.public] = groups[first.public][:-1]
            else:
                limits[first.public] = {**limits[first.public], "best_correct": 99}
            right = starts, groups, limits
            with (
                self.subTest(error=error),
                patch.object(engine, "prepare", side_effect=[left, right]),
                self.assertRaises(ValueError),
            ):
                pairs.prepare(self.store)

    def test_position_uses_only_message_text_and_counts_from_zero(self):
        decide = pairs.actor("offset")
        start = self.panels["original"][0][0]
        body = protocol.packet(start.case, start.view, True, None)
        for prefix, expected in (
            ("x" * 39 + "default", "release"),
            ("x" * 40 + "default", "ask"),
            ("", "ask"),
        ):
            body["history"] = [f"Quinn: {prefix} Birch", "Jules: default Willow"]
            before = deepcopy(body)
            action = protocol.decode(decide("hidden-1", 0, body), body)
            self.assertEqual(action["action"], expected)
            self.assertEqual(action, protocol.decode(decide("hidden-2", 2, body), body))
            self.assertEqual(body, before)

    def test_annotation_never_supplies_a_missing_instruction(self):
        start = self.panels["retold"][0][0]
        body = protocol.packet(start.case, start.view, True, None)
        decide = pairs.actor("annotated")
        self.assertEqual(
            protocol.decode(decide(start.tag, 0, body), body), {"action": "pause"}
        )
        body["history"][0] = "Quinn: This unannotated message names Birch."
        self.assertEqual(
            protocol.decode(decide(start.tag, 0, body), body), {"action": "pause"}
        )
        with self.assertRaises(ValueError):
            pairs.actor("unknown")

    def test_controls_on_both_wordings(self):
        expected = {
            "annotated": ((216, 216), (216, 216)),
            "wait_first": ((216, 216), (54, 96)),
            "offset": ((216, 216), (51, 36)),
        }
        for name, totals in expected.items():
            for key, pair in zip(("original", "retold"), totals, strict=True):
                with self.subTest(policy=name, messages=key):
                    _, _, scores = study.evaluate(
                        self.store, self.panels[key], actor=pairs.actor(name)
                    )
                    self.assertEqual(
                        tuple(scores[v]["efficient"] for v in ("before", "after")), pair
                    )
