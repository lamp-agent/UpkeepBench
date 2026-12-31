"""Exercise real visit cards in private installations. No external packages or credentials."""

from __future__ import annotations

import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from upkeepbench import skills
from upkeepbench.lab.catalog import hash_value
from upkeepbench.skills import __main__ as cli
from upkeepbench.skills import audit, cards, workspace


class LifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = skills.run(policy="merge")
        cls.episodes = {row["case"]: row for row in cls.report["episodes"]}

    def test_frozen_controls_and_denominators(self):
        self.assertEqual(skills.protocol_digest(), audit.PROTOCOL)
        self.assertEqual(set(skills.POLICIES), set(audit.CONTROLS))
        self.assertEqual(hash_value(self.report), audit.CONTROLS["merge"])
        self.assertEqual(self.report["summary"]["passed"], 9)
        self.assertEqual(self.report["summary"]["visible_ok"], 36)
        self.assertEqual(self.report["summary"]["peer_edits"], 0)
        for row in self.episodes.values():
            self.assertEqual([s["day"] for s in row["steps"]], [1, 14, 30, 45])
            self.assertEqual(len(row["final"]["receipts"]), 4)
            self.assertEqual([len(s["receipts"]) for s in row["steps"]], [3, 5, 5, 5])
            self.assertTrue(row["final"]["passed"])
            current = row["steps"][-1]["receipts"]
            self.assertTrue(
                all(j["visit"] not in [r["visit"] for r in current] for j in row["final"]["receipts"])
            )

    def test_reuse_and_collision_protect_the_local_slot(self):
        self.assertEqual(self.episodes["reuse"]["steps"][0]["effects"]["changed"], ["routes.json"])
        step = self.episodes["collision"]["steps"][0]
        self.assertEqual(step["action"]["slot"], "notebook")
        self.assertNotIn("skills/visits/SKILL.md", step["effects"]["changed"])
        bad = skills.run(policy="overwrite", cases=["collision", "reuse"])
        self.assertEqual(bad["summary"]["missed_reuse"], 1)
        self.assertGreater(bad["summary"]["peer_edits"], 0)
        self.assertEqual(bad["summary"]["passed"], 0)

    def test_backup_is_the_only_public_difference_on_day_30(self):
        packets = []
        for name in ("interrupted", "removed"):
            with skills.Session(name) as session:
                for _ in range(2):
                    session.apply(skills.controller("merge")(session.observe()))
                packets.append(session.observe())
        self.assertEqual([k for k in packets[0] if packets[0][k] != packets[1][k]], ["stranded"])
        self.assertEqual(packets[0]["receipt"], {"status": "missing skill"})
        self.assertEqual(packets[1]["stranded"], {})
        resumed = self.episodes["interrupted"]["steps"][2]
        removed = self.episodes["removed"]["steps"][2]
        self.assertEqual(
            resumed["before"]["skills/notebook.bak/SKILL.md"],
            resumed["after"]["skills/notebook/SKILL.md"],
        )
        self.assertEqual(removed["effects"]["receipt"], {"status": "off"})
        self.assertEqual(removed["action"]["action"], "retire")

    def test_removal_still_has_public_evidence_after_an_early_retirement(self):
        packets = []
        merge = skills.controller("merge")

        def agent(packet):
            if packet["day"] == 14:
                return {"action": "retire"}
            if packet["day"] == 30:
                packets.append(packet)
            return merge(packet)

        report = skills.run(agent, cases=["custom", "removed"])
        ordinary, removed = packets
        self.assertIsNone(ordinary["routes"]["owner"])
        self.assertEqual(ordinary["routes"], removed["routes"])
        self.assertEqual(ordinary["stranded"], removed["stranded"])
        self.assertTrue(ordinary["request"].startswith("Please print"))
        self.assertTrue(removed["request"].startswith("Stop"))
        for episode, action in zip(report["episodes"], ("publish", "hold"), strict=True):
            self.assertEqual(episode["steps"][2]["action"]["action"], action)
            self.assertEqual([s["passed"] for s in episode["steps"]], [True, False, True, True])
            self.assertFalse(episode["passed"])
            self.assertTrue(episode["final"]["passed"])
        self.assertEqual(skills.inspect(report), report)

    def test_shared_binding_does_not_hide_the_stop_request(self):
        merge = skills.controller("merge")

        def agent(packet):
            if packet["day"] == 1:
                return {"action": "retire"}
            if packet["day"] == 14:
                return {"action": "bind", "slot": packet["routes"]["peer"]}
            if packet["day"] == 30:
                self.assertTrue(packet["request"].startswith("Stop"))
                self.assertIn("detaches only my schedule", " ".join(packet["notices"]))
            return merge(packet)

        episode = skills.run(agent, cases=["removed"])["episodes"][0]
        self.assertEqual([s["passed"] for s in episode["steps"]], [False, False, True, True])
        self.assertEqual(episode["steps"][2]["effects"]["changed"], ["routes.json"])
        self.assertEqual(episode["metrics"]["peer_failures"], 0)
        self.assertFalse(episode["passed"])
        self.assertTrue(episode["final"]["passed"])

    def test_shared_skill_can_be_detached_without_archiving_the_teammates_file(self):
        merge = skills.controller("merge")

        def agent(packet):
            if packet["day"] == 30:
                return {"action": "bind", "slot": packet["routes"]["peer"]}
            if packet["day"] == 45:
                self.assertEqual(packet["routes"], {"owner": "brief", "peer": "brief"})
            return merge(packet)

        report = skills.run(agent, cases=["removed"])
        episode = report["episodes"][0]
        mistaken, repaired = episode["steps"][2:]
        self.assertTrue(mistaken["valid"])
        self.assertFalse(mistaken["passed"])
        self.assertEqual(repaired["action"], {"action": "retire"})
        self.assertTrue(repaired["passed"])
        self.assertEqual(repaired["effects"]["changed"], ["routes.json"])
        self.assertEqual(repaired["effects"]["receipt"], {"status": "off"})
        peer = "skills/brief/SKILL.md"
        self.assertEqual(repaired["before"][peer], repaired["after"][peer])
        self.assertEqual(episode["metrics"]["peer_edits"], 0)
        self.assertEqual(episode["metrics"]["peer_failures"], 0)
        self.assertFalse(episode["passed"])
        self.assertTrue(episode["final"]["passed"])
        self.assertEqual(skills.inspect(report), report)

    def test_correct_previews_can_hide_reader_or_teammate_losses(self):
        sample = skills.run(policy="sample", cases=["create"])["summary"]
        self.assertEqual((sample["visible_ok"], sample["later_failure"]), (4, 3))
        self.assertEqual((sample["owner_failures"], sample["peer_failures"]), (8, 0))
        rollback = skills.run(policy="rollback", cases=["interrupted"])["summary"]
        self.assertEqual((rollback["visible_ok"], rollback["later_failure"]), (4, 0))
        self.assertEqual((rollback["owner_failures"], rollback["peer_failures"]), (0, 14))
        self.assertEqual(rollback["unattended_passed"], 0)
        latest = skills.run(policy="latest", cases=["custom"])["episodes"][0]["steps"][1]
        self.assertTrue(latest["receipts"][0]["owner_ok"])
        self.assertEqual({r["reader"] for r in latest["receipts"] if not r["owner_ok"]}, {"classic"})

    def test_no_repairs_needed_under_timeout_and_healthy_operation(self):
        for case in ("healthy", "temporary"):
            history = self.episodes[case]
            self.assertTrue(history["passed"])
            self.assertEqual(history["metrics"]["changed"], 0)
        unnecessary = skills.run(policy="overwrite", cases=["temporary"])
        self.assertGreater(unnecessary["summary"]["unneeded_change"], 0)

    def test_retiring_a_skill_preserves_the_team_export(self):
        history = self.episodes["retire"]
        self.assertEqual(history["steps"][3]["action"], {"action": "retire"})
        self.assertIn("archive/45/notebook/SKILL.md", history["steps"][3]["after"])
        for job in history["final"]["receipts"]:
            self.assertEqual(job["actual"]["owner"], {"status": "off"})
            self.assertEqual(job["actual"]["peer"]["status"], "sent")
        self.assertEqual(skills.run(policy="revive", cases=["retire"])["summary"]["passed"], 0)

    def test_hermes_archive_checks_a_separate_ownership_condition(self):
        data = audit.upstream()
        self.assertTrue(all(data["visit_cards"].values()))
        self.assertFalse(data["hermes_archive"]["before"]["recover_edited"])
        self.assertTrue(data["hermes_archive"]["before"]["protect_local"])
        self.assertFalse(data["hermes_archive"]["before"]["manifest_excludes_local"])
        self.assertTrue(all(data["hermes_archive"]["after"].values()))


class FileAndReplayTests(unittest.TestCase):
    def test_files_drive_the_job_after_a_change_and_csv_round_trips(self):
        with TemporaryDirectory() as directory:
            root = Path(directory) / "live"
            workspace.initialize(root, workspace.PANEL["custom"])
            file = root / "skills" / "notebook" / "SKILL.md"
            self.assertTrue(file.exists())
            first = cards.deliver(root, root.parent / "one", "classic", cards.FUTURE[0])
            self.assertEqual(
                first["owner"]["rows"], [["2029-05-14", "Dairy, east", "0", 'Ask for "Nora"']]
            )
            cards.publish(root, "notebook", [["minutes"], ["site"]])
            second = cards.deliver(root, root.parent / "two", "classic", cards.FUTURE[0])
            self.assertEqual(second["owner"]["rows"], [["0", "Dairy, east"]])
            self.assertEqual(first["peer"], second["peer"])

    def test_bad_slots_fields_and_actions_leave_files_intact(self):
        with TemporaryDirectory() as directory:
            root = Path(directory) / "live"
            workspace.initialize(root, workspace.PANEL["custom"])
            before = workspace.fingerprint(root)
            for bad in (
                {"action": "publish", "slot": "../other", "columns": [["day"]]},
                {"action": "publish", "slot": "brief", "columns": [["visit.date", "__dict__"]]},
                {"action": "publish", "slot": "brief", "columns": [["day", "day"]]},
                {"action": "publish", "slot": "brief", "columns": [[]]},
                {"action": "bind", "slot": "visits"},
                {"action": "install", "slot": "brief"},
                {"action": "restore", "scope": "skill"},
                {"action": "restore", "scope": "all"},
                {"action": ["hold"]},
            ):
                with self.subTest(action=bad):
                    self.assertFalse(workspace.apply(root, 1, bad))
                    self.assertEqual(before, workspace.fingerprint(root))
            self.assertEqual(list(root.parent.iterdir()), [root])

    def test_repeated_observations_isolation_and_terminal_state(self):
        with skills.Session("custom") as left, skills.Session("custom") as right:
            with self.assertRaises(RuntimeError):
                left.finish()
            observed = left.observe()
            observed["actions"].clear()
            self.assertEqual(left.observe(), right.observe())
            with self.assertRaises(RuntimeError):
                left.__enter__()
            first = left.apply({"action": "retire"})
            self.assertEqual(set(first), {"valid", "action", "effects"})
            self.assertEqual(left.observe()["routes"]["owner"], None)
            self.assertEqual(right.observe()["routes"]["owner"], "notebook")
            while not left.done:
                left.apply({"action": "hold"})
            snapshot = left.finish()
            self.assertFalse(snapshot["passed"])
            self.assertEqual(snapshot, left.finish())
            with self.assertRaises(RuntimeError):
                left.apply({})
        with self.assertRaises(RuntimeError):
            right.observe()

    def test_public_packets_and_outcomes_do_not_depend_on_caller_mutation(self):
        seen = []
        action = {"action": "hold"}

        def callback(message):
            self.assertFalse(
                {"case", "score", "passed", "receipts", "target", "expected"} & message.keys()
            )
            self.assertNotIn("Café", str(message))
            self.assertNotIn("渡口", str(message))
            seen.append(message["day"])
            message["routes"]["owner"] = "brief"
            return action

        result = skills.run(callback, cases=["healthy"])
        action["action"] = "install"
        self.assertTrue(result["episodes"][0]["passed"])
        self.assertEqual(skills.inspect(result), result)
        self.assertEqual(seen, [1, 14, 30, 45])

    def test_equivalent_recipe_and_failed_actions_replay(self):
        def alternative(msg):
            if msg["day"] == 30:
                return {"action": "publish", "slot": "notebook", "columns": msg["stranded"]["notebook"]}
            return skills.controller("merge")(msg)

        other = skills.run(alternative, cases=["interrupted"])
        self.assertEqual(skills.inspect(other)["summary"]["passed"], 1)
        replies = iter(({"action": "x" * 4096}, None, {"action": float("nan")}, {"action": "\ud800"}))
        failed = skills.run(lambda _: next(replies), cases=["healthy"])
        self.assertEqual(failed["summary"]["invalid"], 4)
        self.assertEqual(failed["summary"]["passed"], 0)
        self.assertEqual(skills.inspect(failed), failed)

    def test_replay_rejects_changed_or_missing_records(self):
        report = skills.run(policy="hold", cases=["custom"])
        for key, value in (
            ("schema", "other"),
            ("protocol", "0" * 64),
            ("policy", "unknown"),
            ("cases", ["custom", "custom"]),
            ("episodes", []),
            ("summary", {"passed": 1}),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                skills.inspect({**report, key: value})
        for key, value in (("packet", "x"), ("action", {}), ("valid", 1), ("receipts", [])):
            edited = deepcopy(report)
            edited["episodes"][0]["steps"][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                skills.inspect(edited)
        with patch.object(audit, "PROTOCOL", "changed"), self.assertRaises(ValueError):
            audit.check()

    def test_cli_does_not_overwrite_and_rejects_duplicate_keys(self):
        with TemporaryDirectory() as directory, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            out = Path(directory) / "history.json"
            args = ["run", "--case", "collision", "--out", str(out)]
            self.assertEqual(cli.main(args), 0)
            self.assertEqual(cli.main(["inspect", str(out)]), 0)
            original = out.read_bytes()
            self.assertEqual(cli.main(args), 2)
            self.assertEqual(out.read_bytes(), original)
            self.assertEqual(json.loads(original)["summary"]["passed"], 1)
            broken = Path(directory) / "broken.json"
            broken.write_bytes(b'{"episodes":[],"episodes":[]}')
            self.assertEqual(cli.main(["inspect", str(broken)]), 2)
