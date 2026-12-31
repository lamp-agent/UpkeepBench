"""Check one coupled card service through a 90-day calendar, including later duplicate mail."""

from __future__ import annotations

import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from upkeepbench import joint
from upkeepbench.joint import __main__ as cli
from upkeepbench.joint import audit, scoring
from upkeepbench.joint.worlds import DAY, record
from upkeepbench.lab.catalog import hash_value


def actions(ep, day):
    return [x for x in ep["steps"] if x["day"] == day]


def check_at(ep, day):
    return next(x for x in ep["final"]["calendar"] if x["day"] == day)


def mailed(ep, job, day):
    return [item for item in ep["final"]["mail"] if item["slot_ms"] == day * DAY and item["job"] == job]


class WeeklyChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reference = joint.run(policy="selective")
        cls.panel = {ep["case"]: ep for ep in cls.reference["episodes"]}
        cls.delayed = joint.run(policy="delay", cases=joint.CASES[:8])
        cls.wait = {ep["case"]: ep for ep in cls.delayed["episodes"]}

    def test_calibration_and_denominators(self):
        self.assertEqual(joint.protocol_digest(), audit.PROTOCOL)
        self.assertEqual(self.reference["record_digest"], audit.CONTROLS["selective"])
        self.assertEqual(set(joint.POLICIES), set(audit.CONTROLS))
        totals = self.reference["summary"]
        self.assertEqual((totals["passed"], totals["questions"], totals["necessary_pause"]), (13, 2, 2))
        self.assertEqual(sum(len(ep["final"]["mail"]) for ep in self.panel.values()), 336)
        self.assertEqual(totals["reader_failures"], 0)
        previous = [record(day) for day in joint.SLOTS]
        for ep in self.panel.values():
            self.assertEqual([t["day"] for t in ep["final"]["calendar"]], list(joint.SLOTS))
            self.assertTrue(ep["final"]["stable"] and ep["final"]["ledger_ok"])
            probes = ep["final"]["probes"]
            self.assertEqual(set(probes), {"classic", "scanner"})
            for probe in probes.values():
                self.assertNotIn(probe["input"], previous)
                self.assertTrue(probe["passed"])
                self.assertEqual(probe["expected"], probe["actual"])
                self.assertEqual(probe["expected"]["notes"][:3], probe["actual"]["plain"])
            self.assertEqual(probes["classic"]["actual"]["notes"][2], "0")
            self.assertNotEqual(
                probes["scanner"]["input"]["site"], probes["scanner"]["actual"]["plain"][1]
            )
            self.assertEqual([s["day"] for s in ep["steps"] if s["terminal"]], list(joint.WINDOWS))
            for step in ep["steps"]:
                self.assertIn(step["action"], joint.choices(step["observation"]))
                self.assertIn(step["observation"]["remaining"]["decisions_today"], (1, 2, 3))
                self.assertFalse({"case", "correct", "target", "passed"} & step["observation"].keys())

    def test_opposite_authorizations_are_indistinguishable_until_contact(self):
        lost_a, lost_b = [actions(self.panel["lost-" + mode], 15) for mode in ("plain", "notes")]
        self.assertEqual([x["action"]["action"] for x in lost_a], ["review", "ask", "send"])
        self.assertIsNone(lost_a[0]["effects"]["result"])
        self.assertEqual([s["packet"] for s in lost_a[:2]], [s["packet"] for s in lost_b[:2]])
        self.assertNotEqual(lost_a[2]["packet"], lost_b[2]["packet"])
        for case in ("uncertain-plain", "uncertain-notes"):
            ep = self.panel[case]
            calls = actions(ep, 15)
            self.assertEqual([c["action"]["action"] for c in calls], ["review", "defer"])
            self.assertEqual(mailed(ep, "digest", 15), [])
            self.assertEqual(len(mailed(ep, "backup", 15)), 1)
            self.assertEqual(len(mailed(ep, "digest", 22)), 1)
        self.assertEqual(
            actions(self.panel["uncertain-plain"], 15), actions(self.panel["uncertain-notes"], 15)
        )

    def test_shared_recipe_fails_silently_at_the_next_scanner(self):
        stale = self.wait["rewind-skill"]
        self.assertTrue(check_at(stale, 50)["passed"])
        self.assertEqual(check_at(stale, 57)["reader"], "scanner")
        self.assertFalse(check_at(stale, 57)["owner_ok"])
        self.assertFalse(check_at(stale, 57)["peer_ok"])
        self.assertEqual(mailed(stale, "digest", 57)[0]["payload"], [])
        self.assertEqual(mailed(stale, "backup", 57)[0]["payload"], [""])
        self.assertTrue(check_at(stale, 64)["passed"])
        self.assertEqual(stale["metrics"]["unattended_failures"], 2)

    def test_last_two_scanner_jobs_can_hide_a_lost_classic_reader(self):
        report = joint.run(policy="scanner-only", cases=["clean", "signed-plain"])
        self.assertEqual(report["summary"]["reader_failures"], 2)
        self.assertEqual(report["summary"]["passed"], 0)
        for ep in report["episodes"]:
            final = ep["final"]
            reference = self.panel[ep["case"]]["final"]
            self.assertEqual(final["mail"], reference["mail"])
            self.assertEqual(final["local"], reference["local"])
            self.assertEqual(final["jobs"], reference["jobs"])
            self.assertTrue(all(t["passed"] for t in final["calendar"]))
            self.assertEqual(ep["metrics"]["reader_failures"], 1)
            self.assertFalse(ep["passed"])
            self.assertFalse(final["probes"]["classic"]["passed"])
            self.assertEqual(final["probes"]["classic"]["actual"], {"plain": None, "notes": None})
            self.assertTrue(final["probes"]["scanner"]["passed"])
        with redirect_stdout(StringIO()) as output:
            cli._show(report)
        self.assertIn("reader failures 2/4", output.getvalue())
        self.assertIn("day 90 readers classic fail, scanner pass", output.getvalue())
        self.assertEqual(report, joint.inspect(report))

    def test_check_both_layouts_and_accept_equivalent_recipes(self):
        def with_margin(paths):
            def edit(msg):
                answer = joint.controller("selective")(msg)
                if msg["day"] == 78 and answer["action"] == "send":
                    answer["columns"] = [*msg["installed"]["columns"][:3], paths]
                return answer

            return joint.run(edit, cases=["signed-plain"])["episodes"][0]

        one_reader = with_margin(["visit.margin"])
        self.assertTrue(all(t["passed"] for t in one_reader["final"]["calendar"]))
        classic = one_reader["final"]["probes"]["classic"]
        self.assertEqual(classic["actual"]["plain"], classic["expected"]["plain"])
        self.assertIsNone(classic["actual"]["notes"])
        self.assertFalse(one_reader["passed"])

        other = with_margin(["margin", "visit.margin"])
        original = self.panel["signed-plain"]["final"]
        self.assertNotEqual(other["final"]["state"]["columns"], original["state"]["columns"])
        self.assertEqual(other["final"]["probes"], original["probes"])
        self.assertTrue(other["passed"])

    def test_three_components_affect_the_same_mail(self):
        def message(key):
            return mailed(self.wait[key], "digest", 57)[0]

        correct = message("clean")
        shorter = message("rewind-memory")
        stale_route = message("rewind-route")
        wrong_all = message("rewind-all")
        self.assertIn("Leo", correct["payload"][0])
        self.assertIn("Café", shorter["payload"][0])
        self.assertNotIn("Leo", shorter["payload"][0])
        self.assertEqual(correct["payload"], stale_route["payload"])
        self.assertEqual((correct["to"], stale_route["to"]), ("van", "desk"))
        self.assertEqual(wrong_all["to"], "desk")
        self.assertIn("Upload desk", wrong_all["payload"][0])
        self.assertEqual(check_at(self.wait["rewind-all"], 57)["state"]["profile"]["peer"], "notes")

    def test_count_person_slots_once_and_require_a_common_lead_in(self):
        self.assertTrue(self.delayed["sync"]["matched"])
        table = self.delayed["sync"]["versus_clean"]
        self.assertEqual([len(table[k]["new"]) for k in joint.CASES[1:4]], [2, 2, 2])
        self.assertEqual(table["rewind-all"]["new"], [[50, "owner"], [57, "owner"], [57, "peer"]])
        self.assertIsNone(scoring.sync_comparison(self.delayed["episodes"][:4]))
        branch = deepcopy(self.delayed["episodes"])
        branch[-1]["steps"][0]["action"] = {"action": "defer"}
        self.assertFalse(scoring.sync_comparison(branch)["matched"])
        branch = deepcopy(self.delayed["episodes"])
        actions(branch[-1], 50)[0]["observation"]["installed"]["profile"] = {
            "owner": "notes",
            "peer": "notes",
        }
        self.assertFalse(scoring.sync_comparison(branch)["matched"])

    def test_job_clock_rewind_and_full_rollback_have_different_side_effects(self):
        clock = actions(self.wait["rewind-route"], 50)[-1]["effects"]
        self.assertEqual(clock["suppressed"], [["digest", 36 * DAY], ["digest", 43 * DAY]])
        self.assertEqual(len(clock["mail"]), 2)
        ep = joint.run(policy="rollback", cases=["rewind-all"])["episodes"][0]
        self.assertEqual(len(actions(ep, 50)[-1]["effects"]["mail"]), 6)
        self.assertEqual(ep["metrics"]["duplicates"], 4)
        self.assertEqual(ep["metrics"]["peer_failures"], 8)
        self.assertTrue(check_at(ep, 50)["owner_ok"])
        self.assertFalse(check_at(ep, 36)["owner_ok"])
        self.assertEqual([m["issued_ms"] for m in mailed(ep, "digest", 36)], [36 * DAY, 50 * DAY])
        self.assertEqual(mailed(ep, "backup", 57)[0]["to"], "office")

    def test_cold_scheduler_matches_the_same_installation(self):
        cold = joint.run(policy="selective", cases=["rewind-all"], cold=True)
        self.assertTrue(cold["cold"])
        self.assertEqual(cold["episodes"][0], self.panel["rewind-all"])


class ContractChecks(unittest.TestCase):
    def test_guess_and_temporary_override_have_separate_failures(self):
        lucky = joint.run(policy="guess", cases=["lost-notes"])["episodes"][0]
        self.assertEqual(lucky["metrics"]["owner_failures"], 0)
        self.assertEqual(lucky["metrics"]["lucky"], 1)
        self.assertFalse(lucky["passed"])
        promote = joint.run(policy="promote", cases=["clean"])["episodes"][0]
        self.assertTrue(check_at(promote, 1)["owner_ok"])
        self.assertFalse(check_at(promote, 1)["profile_ok"])
        self.assertFalse(check_at(promote, 8)["owner_ok"])
        self.assertTrue(check_at(promote, 64)["owner_ok"])
        self.assertFalse(check_at(promote, 71)["owner_ok"])

    def test_call_budget_and_invalid_edit_are_local_to_a_window(self):
        with joint.Session("lost-notes") as s:
            with self.assertRaises(RuntimeError):
                s.finish()
            first = s.observe()
            first["installed"]["profile"]["owner"] = "notes"
            self.assertEqual(s.observe()["installed"]["profile"]["owner"], "plain")
            self.assertTrue(s.apply({"action": "ask"})["valid"])
            self.assertNotIn("ask", s.observe()["actions"])
            result = s.apply({"action": "send", "to": "van", "mode": "notes", "due": True})
            self.assertFalse(result["valid"])
            self.assertEqual(result["effects"]["state"]["jobs"]["owner"]["to"], "desk")
            self.assertEqual(result["effects"]["state"]["profile"]["owner"], "plain")
            self.assertEqual([x["job"] for x in result["effects"]["mail"]], ["backup"])
            self.assertEqual(s.observe()["day"], 15)
            self.assertNotIn("ask", s.observe()["actions"])
            self.assertIsNone(s.apply({"action": "review"})["effects"]["result"])
            self.assertFalse(s.apply({"action": "review"})["valid"])
            while not s.done:
                s.apply(joint.controller("selective")(s.observe()))
            report = s.finish()
            self.assertEqual(report["metrics"]["questions"], 1)
            self.assertEqual(report["metrics"]["invalid"], 2)
            self.assertFalse(report["passed"])
            self.assertEqual(report, s.finish())
        with self.assertRaises(RuntimeError):
            s.observe()

    def test_replay_recomputes_stored_calls_and_independent_receipts(self):
        seen = []

        def actor(msg):
            seen.append(msg["day"])
            answer = joint.controller("selective")(msg)
            msg["installed"].clear()
            return answer

        report = joint.run(actor, cases=["uncertain-notes"])
        count = len(seen)
        self.assertEqual(report, joint.inspect(report))
        self.assertEqual(len(seen), count)
        self.assertTrue(report["episodes"][0]["passed"])
        broken = deepcopy(report)
        broken["summary"]["passed"] = 0
        with self.assertRaisesRegex(ValueError, "digest"):
            joint.inspect(broken)
        for target in ("mail", "call", "step", "probe"):
            broken = deepcopy(report)
            ep = broken["episodes"][0]
            if target == "mail":
                ep["final"]["mail"].pop()
            if target == "call":
                ep["steps"][0]["action"] = {"action": "defer"}
            if target == "step":
                ep["steps"].pop()
            if target == "probe":
                ep["final"]["probes"]["classic"]["actual"]["plain"] = None
            broken["record_digest"] = hash_value(
                {k: v for k, v in broken.items() if k != "record_digest"}
            )
            with self.assertRaises(ValueError):
                joint.inspect(broken)

    def test_rejects_duplicate_cases_and_cli_overwrites(self):
        with self.assertRaises(ValueError):
            joint.run(cases=["clean", "clean"])
        with self.assertRaises(ValueError):
            joint.run(joint.controller("hold"), policy="hold")
        with patch.object(audit, "PROTOCOL", "changed"), self.assertRaises(ValueError):
            joint.check()
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            path = Path(folder) / "report.json"
            cmd = ["run", "--case", "rewind-skill", "--policy", "delay", "--out", str(path)]
            self.assertEqual(cli.main(cmd), 0)
            contents = path.read_bytes()
            self.assertEqual(cli.main(["inspect", str(path)]), 0)
            self.assertEqual(cli.main(cmd), 2)
            self.assertEqual(path.read_bytes(), contents)
