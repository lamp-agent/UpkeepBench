"""Check the paired intervention, including null writes, recurrence and the on-disk jobs."""

from __future__ import annotations

import csv
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from upkeepbench.followup import source, study, worker
from upkeepbench.followup.__main__ import EXAMPLE, export


def sample(policy="once", **cohort):
    return study.run(policy=policy, cohort={"case": EXAMPLE, **cohort}, cold=False)["pairs"][0]


class FollowupTests(TestCase):
    def test_projection_has_four_cells_two_speakers_and_no_missing_batches(self):
        data = source.load()
        for actor in source.ACTORS:
            index = data["decisions"][actor]
            self.assertEqual(len(index), 576)
            seen = set()
            for repeat in ("first", "repeat"):
                for seed in source.starts(data, study.DEFAULTS | {"origin": actor, "repeat": repeat}):
                    self.assertNotIn(seed["key"], seen)
                    seen.add(seed["key"])
                    key, person = seed["key"].split("/")
                    self.assertIn(person, seed["target"])
                    self.assertIn(key, index)
                    for name in seed["target"]:
                        self.assertIn(seed["installed"][name], seed["options"][name])
                    peer = seed["peer"]
                    self.assertNotIn(seed["peer_update"], (seed["target"][peer], seed["initial"][peer]))
            self.assertEqual(len(seen), 1152)

    def test_quinn_intervention_does_not_rewind_jules(self):
        pair = sample()
        a, b = pair["applied"], pair["withheld"]
        self.assertEqual(a["opening"], {"Jules": "Maple", "Quinn": "Birch"})
        self.assertEqual(b["opening"], {"Jules": "Maple", "Quinn": "Cedar"})
        self.assertEqual(
            [s["after"]["Jules"] for s in a["steps"]], ["Maple", "Willow", "Willow", "Willow"]
        )
        self.assertEqual([s["external"] for s in a["steps"]][:2], [{}, {"Jules": "Willow"}])
        self.assertEqual(pair["outcome"]["lost"], [1, 14, 30])
        self.assertTrue(pair["outcome"]["recurrence_after_damage"])
        self.assertEqual(pair["outcome"]["first_supported_repair"], 7)
        self.assertEqual(sample("verify")["outcome"]["lost"], [1])
        self.assertEqual(sample("leave")["outcome"]["lost"], [1, 7, 14, 30])
        self.assertTrue(sample("rollback")["outcome"]["peer_damaged"])

    def test_no_delivery_harm_and_sync_is_not_credited_to_controller(self):
        early = sample("verify", receipts="early")["outcome"]
        self.assertTrue(early["damage_without_loss"])
        self.assertTrue(early["repair_before_delivery"])
        self.assertTrue(early["sync_reopened"])
        self.assertFalse(early["recurrence"])
        earlier = sample("leave", sync="earlier")["outcome"]
        self.assertTrue(earlier["automatic_recovery"])
        self.assertIsNone(earlier["first_supported_repair"])
        self.assertEqual(earlier["lost"], [1, 7])
        self.assertFalse(sample(sync="none")["outcome"]["recurrence"])

    def test_valid_update_withheld_hurts_only_the_alternative(self):
        result = sample("leave", case=EXAMPLE.replace("Quinn", "Jules"))["outcome"]
        self.assertTrue(result["opening_benefit"])
        self.assertFalse(result["opening_damage"])
        self.assertEqual(result["gained"], list(study.DAYS))
        self.assertEqual(result["lost"], [])

    def test_fresh_job_processes_and_tamper_rejection(self):
        run = study.run(policy="once", cohort={"case": EXAMPLE})
        self.assertEqual(run["deliveries"], 16)
        self.assertTrue(run["cold"])
        self.assertEqual(study.inspect(run), run)
        changed = deepcopy(run)
        changed["cold"] = False
        changed["pairs"][0]["applied"]["steps"][0]["deliveries"][0][-1] = "Cedar"
        with self.assertRaisesRegex(ValueError, "replay"):
            study.inspect(changed)
        with self.assertRaises(ValueError):
            study.inspect({"protocol": source.digest()})
        with self.assertRaises(ValueError):
            study.run(policy="once", cohort={"case": "other"})

    def test_controller_cannot_conceal_a_missing_synchronization(self):
        real = worker.install

        def skip_snapshot(path, updates):
            if updates[0] != {"Quinn": "Birch"}:
                real(path, updates)

        with patch.object(worker, "install", side_effect=skip_snapshot):
            with self.assertRaisesRegex(ValueError, "before maintenance"):
                sample("verify")
        report = study.run(policy="once", cohort={"case": EXAMPLE}, cold=False)
        report["protocol"] = study.ORIGINAL
        self.assertEqual(study.inspect(report), report)

    def test_wrong_queue_minute_fails_even_if_profile_is_correct(self):
        case = "first-11-reminders-1111-after-none/Kit"
        self.assertEqual(sample("verify", case=case)["applied"]["steps"][1]["deliveries"][0][-1], 540)
        with patch.object(worker, "minutes", return_value=0):
            with self.assertRaisesRegex(ValueError, "queue"):
                sample("verify", case=case)

    def test_callback_receives_no_grade_and_does_not_mutate_snapshots(self):
        observed = []

        def collect(packet):
            observed.append(packet)
            for key in ("case", "targets", "correct", "person", "arm", "sync", "outcome", "seed"):
                self.assertNotIn(key, packet)
            packet["profile"].clear()
            return {"set": {"wrong": "user"}}

        run = study.run(actor=collect, cohort={"case": EXAMPLE}, cold=False)
        self.assertEqual(study.inspect(run), run)
        self.assertEqual(run["summary"]["invalid"], 4)
        self.assertEqual(len(observed), run["pairs"][0]["calls"])
        self.assertFalse(observed[0]["receipts"])
        self.assertEqual(len(run["pairs"][0]["applied"]["steps"][0]["before"]), 2)
        observed.clear()
        same = study.run(
            actor=collect, cohort={"case": EXAMPLE.replace("11-invoices", "00-invoices")}, cold=False
        )
        self.assertEqual(len(observed), 4)
        self.assertEqual(same["pairs"][0]["applied"], same["pairs"][0]["withheld"])
        self.assertEqual(study.inspect(same), same)

    def test_pair_day_export_and_no_overwrite(self):
        run = study.run(policy="leave", cohort={"case": EXAMPLE}, cold=False)
        with TemporaryDirectory() as d:
            path = Path(d) / "pairs.csv"
            export(run, path)
            with path.open(encoding="utf8") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 4)
            self.assertTrue(
                all(r["applied_correct"] == "False" and r["withheld_correct"] == "True" for r in rows)
            )
            with self.assertRaises(FileExistsError):
                export(run, path)
