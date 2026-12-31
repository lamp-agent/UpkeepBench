"""Check the published receipts and exercise each service with different work."""

import json
import re
from collections import Counter
from copy import deepcopy
from itertools import permutations
from unittest import TestCase
from unittest.mock import patch

from upkeepbench.services.operations import CATALOG, execute


class OperationsTests(TestCase):
    def test_joint_catalogue_contract(self):
        self.assertEqual(
            Counter(c["domain"] for c in CATALOG.values()), {"files": 2, "reminders": 2, "data": 2}
        )
        self.assertEqual(json.loads(json.dumps(CATALOG, allow_nan=False)), CATALOG)
        for slug, case in CATALOG.items():
            with self.subTest(slug=slug):
                self.assertRegex(slug, r"^[a-z]+(-[a-z]+)*$")
                self.assertEqual(
                    set(case), {"domain", "owner", "title", "setting", "options", "jobs", "expected"}
                )
                self.assertTrue(all(case[k].strip() for k in ("owner", "title", "setting")))
                self.assertEqual(len(case["options"]), 3)
                for a, b in permutations(case["options"], 2):
                    self.assertNotIn(a.casefold(), b.casefold())
                self.assertEqual(len(case["jobs"]), 3)
                self.assertEqual(len({job["request"] for job in case["jobs"]}), 3)
                for job, receipts in zip(case["jobs"], case["expected"], strict=True):
                    self.assertTrue(job["request"].strip())
                    self.assertEqual(set(receipts), set(case["options"]))
                    self.assertEqual(
                        len({json.dumps(value, sort_keys=True) for value in receipts.values()}), 3
                    )
                    for setting in receipts:
                        self.assertNotRegex(job["request"].casefold(), re.escape(setting.casefold()))
                with self.assertRaises(ValueError):
                    execute(slug, case["jobs"][0], "unsupported")

    def test_all_54_receipts_without_access_to_hand_calculations(self):
        for slug, case in CATALOG.items():
            with patch.dict(case, expected=None):
                jobs = deepcopy(case["jobs"])
                orders = [
                    {setting: execute(slug, job, setting) for setting in case["options"]} for job in jobs
                ]
                self.assertEqual(jobs, case["jobs"])
            self.assertEqual(orders, case["expected"], slug)

    def test_photo_roll_never_reuses_an_occupied_name(self):
        shot = {
            "file": "film.png",
            "captured": "2029-01-01T23:45-08:00",
            "site": "Sea",
            "device": "Aspen",
        }
        order = {"shots": [shot, shot], "occupied": ["2029-01-01/film (2).PNG"]}
        expected = ["2029-01-01/film.png", "2029-01-01/film (3).png"]
        self.assertEqual(execute("photo-roll", order, "day")["copies"], expected)
        order["occupied"].extend(expected)
        self.assertEqual(
            execute("photo-roll", order, "day")["copies"],
            ["2029-01-01/film (4).png", "2029-01-01/film (5).png"],
        )
        self.assertEqual(
            execute("photo-roll", order, "camera")["copies"], ["Aspen/film.png", "Aspen/film (2).png"]
        )

    def test_sync_retains_unique_and_shared_files_whatever_the_conflict_rule(self):
        job = {"desk": {"label": "mint", "box": "2"}, "cloud": {"label": "mint", "crate": "4"}}
        for option in CATALOG["sync-conflict"]["options"]:
            self.assertEqual(execute("sync-conflict", job, option)["files"], job["desk"] | job["cloud"])
        job["cloud"]["box"] = "7"
        job["cloud"]["box (2)"] = "9"
        merged = execute("sync-conflict", job, "both")["files"]
        self.assertEqual(
            merged, {"box": "2", "box (2)": "9", "box (3)": "7", "crate": "4", "label": "mint"}
        )

    def test_pickup_absolute_duration_and_local_workday(self):
        job = {"appointment": "2028-01-04T11:00+01:00", "closed": []}
        self.assertEqual(execute("pickup-alert", job, "workday")["alert"], "2028-01-03T08:00Z")
        job["closed"].append("2028-01-03")
        self.assertEqual(execute("pickup-alert", job, "workday")["alert"], "2027-12-31T08:00Z")
        other = dict(job, appointment="2028-01-04T10:00+00:00")
        for option in ("90 min", "24 h"):
            self.assertEqual(
                execute("pickup-alert", job, option), execute("pickup-alert", other, option)
            )

    def test_quiet_end_is_not_part_of_bundle(self):
        job = {
            "quiet": ["09:10", "09:20"],
            "messages": [
                ["2029-01-03T09:20", "late"],
                ["2029-01-03T09:10", "first"],
                ["2029-01-03T09:09", "early"],
                ["2029-01-03T09:12", "second"],
            ],
        }
        early, late = ["2029-01-03T09:09", ["early"]], ["2029-01-03T09:20", ["late"]]
        self.assertEqual(execute("quiet-hours", job, "mute")["alerts"], [early, late])
        self.assertEqual(
            execute("quiet-hours", job, "bundle")["alerts"],
            [early, ["2029-01-03T09:20", ["first", "second"]], late],
        )

    def test_stock_reordering_does_not_change_numerical_round(self):
        header = "item,round,units\n"
        lines = ['"Tin, large",4,7\n', '"Tin, large",13,1\n', '"Tin, large",8,22\n']
        for order in permutations(lines):
            for name, units in (("latest", 1), ("peak", 22), ("sum", 30)):
                job = {"sheet": header + "".join(order)}
                self.assertEqual(execute("stock-count", job, name)["stock"], {"Tin, large": units})
        with self.assertRaises(ValueError):
            execute("stock-count", {"sheet": header + lines[0] + lines[0]}, "sum")

    def test_sensor_linear_rounds_ties_once_and_respects_corrections(self):
        fresh = {"readings": [[0, 2], [2, 3], [4, 4]]}
        corrected = {"readings": [[4, -12], *fresh["readings"]]}
        expected = {"samples": [[0, 2], [1, 2], [2, 3], [3, 4], [4, 4]], "total": 15}
        self.assertEqual(execute("sensor-readings", fresh, "linear"), expected)
        for name in CATALOG["sensor-readings"]["options"]:
            self.assertEqual(
                execute("sensor-readings", fresh, name), execute("sensor-readings", corrected, name)
            )

    def test_reject_ambiguous_sources(self):
        with self.assertRaises(ValueError):
            execute("sync-conflict", {"desk": {"Word": "x"}, "cloud": {"word": "y"}}, "device")
        with self.assertRaises(ValueError):
            execute("pickup-alert", {"appointment": "2028-08-26T11:00", "closed": []}, "90 min")
        with self.assertRaises(ValueError):
            execute("quiet-hours", {"quiet": ["09:00", "09:00"], "messages": []}, "bundle")
        with self.assertRaises(ValueError):
            execute("sensor-readings", {"readings": [[1440, 0]]}, "hold")
        with self.assertRaises(ValueError):
            execute("unknown", {}, "unknown")
