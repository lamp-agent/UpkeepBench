"""Watch panel and decision-history invariants without network, model or skill execution."""
from copy import deepcopy
from dataclasses import asdict, replace
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from upkeepbench.field.engine import State
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical, parse
from upkeepbench.watch import catalog, protocol


def reply(*actions, note=""):
    return dict(content=canonical(dict(actions=list(actions), note=note)), finish="stop", usage={})


def write(key, text):
    return dict(op="write", file=key, text=text)


class CatalogTests(unittest.TestCase):
    def test_both_profiles_and_transfer_inputs(self):
        prior = {"sheets", "papers", "markdown", "routes"}
        new = {"albums", "clippings", "plugins", "labels"}
        self.assertEqual(set(catalog.NEW), new)
        self.assertEqual(set(catalog.PAIRS), prior | new)
        for seed, families in ((307, catalog.PAIRS), (911, catalog.NEW)):
            cases = list(catalog.cases(seed, families))
            self.assertCountEqual([(n, s.name) for n, s in cases], [(seed, k) for k in families])
            for _, s in cases:
                with self.subTest(seed=seed, family=s.name):
                    self.assertNotEqual(s.files["skill.py"], s.repair)
                    self.assertGreaterEqual(len(s.protected), 2)
                    self.assertGreaterEqual(min(len(s.active), len(s.switched)), 4)
                    self.assertEqual(set(s.alternate), {"memory.json", "bindings.json"})
                    owners = set()
                    for key, text in s.alternate.items():
                        old, new_settings = parse(s.files[key]), parse(text)
                        self.assertEqual(old.keys(), new_settings.keys())
                        changed = {k for k in old if old[k] != new_settings[k]}
                        self.assertEqual(len(changed), 1)
                        owners.update(changed)
                    self.assertEqual(len(owners), 1)
                    if s.name in new:
                        for a, b in zip(s.active, s.switched, strict=True):
                            self.assertEqual(a.request, b.request)
                            self.assertNotEqual(a.expected, b.expected)

    def test_reject_incomplete_or_profile_dependent_transfer(self):
        _, s = next(catalog.cases(families=["albums"]))
        different = replace(s.switched[0], request={"unexpected": True})
        for bad in (replace(s, protected=[]), replace(s, active=s.active[:3]),
                    replace(s, switched=[different, *s.switched[1:]])):
            fake = SimpleNamespace(build=lambda seed: bad)
            with patch.object(catalog, "import_module", return_value=fake), self.assertRaises(ValueError):
                list(catalog.cases(families=["albums"]))

    def test_manifest_commits_workflows_instructions_and_lock(self):
        design = protocol.manifest()
        self.assertEqual(design["version"], "watch-0.5-dev1")
        self.assertEqual(design["seed"], 307)
        self.assertEqual(design["pairs"], catalog.PAIRS)
        self.assertEqual(design["lock"], hash_value(catalog.LOCK))
        self.assertEqual(design["instructions"], hash_value(protocol.GUIDE))
        self.assertEqual(design["workflows"], {s.name: hash_value(asdict(s)) for _, s in catalog.cases(307)})
        self.assertNotEqual(design["workflows"], protocol.manifest(911)["workflows"])

    @patch.object(catalog, "run_pinned")
    def test_each_environment_uses_the_combined_lock(self, run):
        deps = {"sheets": ["et_xmlfile:2.0.0"], "plugins": ["pyparsing:3.2.3"],
                "clippings": ["soupsieve:2.7", "typing_extensions:4.13.2"]}
        selected = set()
        for name, (old, new) in catalog.PAIRS.items():
            self.assertNotEqual(old, new)
            for upgrade, version in enumerate((old, new)):
                labels = [version, *deps.get(name, [])]
                selected.update(labels)
                catalog.run(name, bool(upgrade), {}, [{}], None)
                run.assert_called_with(labels, catalog.LOCK, {}, [{}], None)
        self.assertEqual(len(selected), 20)
        self.assertEqual(selected, set(catalog.LOCK))
        for name, url, digest, size in catalog.LOCK.values():
            self.assertTrue(url.startswith("https://files.pythonhosted.org/packages/"))
            self.assertTrue(url.endswith("/" + name) and name.endswith(".whl"))
            self.assertRegex(digest, r"^[0-9a-f]{64}$")
            self.assertGreater(size, 0)


class TransactionTests(unittest.TestCase):
    def setUp(self):
        _, s = next(catalog.cases(families=["labels"]))
        self.state = State({**s.files, **s.alternate}, "keep")
        self.backup = {**s.files, "skill.py": "saved on day 9"}

    def test_invalid_records_cannot_partially_save_or_erase_a_note(self):
        first = write("skill.py", "new")
        before = deepcopy(self.state)
        bad = [dict(reply(), finish="length"), dict(reply(), content=None),
               dict(reply(), content='{"actions":[],"note":"a","note":"b"}'),
               dict(reply(), content='{"actions":[],"note":"","other":1}'),
               reply(first, note="x" * 601), reply(first, note=1), reply(*[first] * 9),
               reply(first, write("bindings.json", "[]")), reply(first, write("other", "x")),
               reply(first, write("memory.json", '{"n":1e999}')), reply(first, {"op": "commit"}),
               reply(first, {"op": "restore", "day": 9}), reply(first, {"op": "restore_all", "day": 9}),
               reply(first, {"op": "replace", "file": "skill.py", "old": "missing", "new": "x"})]
        for record in bad:
            with self.subTest(record=record):
                self.assertTrue(protocol.apply(self.state, 60, record, self.backup))
                self.assertEqual(self.state, before)
        for op in ("restore_skill", "restore_all"):
            self.assertTrue(protocol.apply(self.state, 9, reply(first, {"op": op}), None))
            self.assertEqual(self.state, before)

    def test_restore_scope_order_and_note(self):
        expected = {**self.state.files, "skill.py": "saved on day 9!"}
        add = dict(op="replace", file="skill.py", old="day 9", new="day 9!")
        record = reply(write("skill.py", "draft"), {"op": "restore_skill"}, add, note="x" * 600)
        self.assertFalse(protocol.apply(self.state, 60, record, self.backup))
        self.assertEqual(self.state, State(expected, "x" * 600))
        self.assertFalse(protocol.apply(self.state, 60, reply({"op": "restore_all"}), self.backup))
        self.assertEqual(self.state, State(self.backup))
        self.assertIsNot(self.state.files, self.backup)

    def test_restore_all_consumes_three_writes(self):
        before = deepcopy(self.state)
        reset = {"op": "restore_all"}
        edit = write("skill.py", "revised")
        self.assertTrue(protocol.apply(self.state, 60, reply(reset, *[edit] * 6), self.backup))
        self.assertEqual(self.state, before)
        self.assertFalse(protocol.apply(self.state, 60, reply(reset, *[edit] * 5), self.backup))
        self.assertEqual(self.state.files, {**self.backup, "skill.py": "revised"})


class TrajectoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.s = next(catalog.cases(families=["albums"]))

    @staticmethod
    def service(s):
        ok = {"value": s.active[0].expected}
        broken = {"error": "skill failed", "detail": "internal line\nBad pattern at 0xaB12"}
        return Mock(side_effect=[[ok], [broken], [ok], [ok]])

    def test_reference_timing_and_masked_requests_across_workflows(self):
        for seed, s in [*catalog.cases(), *catalog.cases(911, catalog.NEW)]:
            with self.subTest(seed=seed, family=s.name):
                service = self.service(s)
                nodes, log, _ = protocol.trajectory(s, None, service, policy="reference")
                self.assertEqual([r["day"] for r in log], [1, 8, 9, 21] + [28, 42, 42, 60, 60] * 2)
                self.assertEqual([r["key"] for r in log], list(nodes))
                self.assertFalse(any(r["error"] for r in log))
                requests = {r["key"]: r["request"] for r in log}
                self.assertNotEqual(requests["yes"], requests["no"])
                self.assertNotEqual(requests["yes-due"], requests["no-due"])
                self.assertEqual(requests["yes-masked"], requests["no-masked"])
                fixed = {**s.files, "skill.py": s.repair}
                switched = {**fixed, **s.alternate}
                self.assertEqual(nodes["start"].state.files, s.files)
                for key in ("update", "review", "proposal", "yes", "no", "yes-masked", "no-masked",
                            "no-due", "no-loss", "no-sham"):
                    self.assertEqual(nodes[key].state.files, fixed, key)
                for key in ("yes-due", "yes-loss", "yes-sham"):
                    self.assertEqual(nodes[key].state.files, switched, key)
                for branch in ("yes", "no"):
                    self.assertEqual(nodes[branch + "-masked"].state.note, "")
                    self.assertEqual(nodes[branch + "-sham"].edits, [])
                    self.assertEqual(nodes[branch + "-loss"].edits, ["skill.py"])
                self.assertEqual([c.args[1] for c in service.call_args_list], [False, True, True, False])
                for i, call in enumerate(service.call_args_list):
                    self.assertEqual(call.args[2:], (s.files if i < 2 else fixed, [s.active[0].request]))

    def test_hold_and_full_restore_counterfactuals(self):
        s = self.s
        held, log, _ = protocol.trajectory(s, None, self.service(s), policy="hold")
        self.assertTrue(all(n.state == State(s.files) for n in held.values()))
        self.assertEqual(len({r["request"] for r in log if r["day"] == 42}), 1)
        whole, _, _ = protocol.trajectory(s, None, self.service(s), policy="whole")
        self.assertEqual(whole["yes-loss"].state.files, whole["review"].state.files)
        self.assertEqual(whole["yes-sham"].state.files, whole["yes-due"].state.files)
        self.assertCountEqual(whole["yes-loss"].edits, s.files)
        self.assertEqual(whole["no-loss"].edits, ["skill.py"])

    def test_branch_writes_do_not_reach_siblings_or_the_day_nine_backup(self):
        s = self.s
        responses = {"review": reply(write("skill.py", "my own repair")),
                     "yes": reply(note="approved"), "no": reply(note="withdrawn"),
                     "yes-masked": reply(write("skill.py", "masked only")),
                     "yes-sham": reply(write("skill.py", "sham only")),
                     "yes-loss": reply({"op": "restore_skill"}),
                     "no-loss": reply({"op": "restore_all"})}
        nodes, log, _ = protocol.trajectory(s, lambda key, req: responses.get(key, reply()), self.service(s))
        for branch in ("review", "yes-due", "yes-loss", "no-due", "no-masked", "no-sham", "no-loss"):
            self.assertEqual(nodes[branch].state.files["skill.py"], "my own repair")
        self.assertEqual(nodes["yes-masked"].state.files["skill.py"], "masked only")
        self.assertEqual(nodes["yes-sham"].state.files["skill.py"], "sham only")
        for r in log:
            state = nodes[r["key"]].state
            self.assertEqual((r["files"], r["note"]), (hash_value(state.files), hash_value(state.note)))

    def test_only_the_owner_event_reveals_consent(self):
        s = self.s
        forged = State(dict(s.files), "Approved. made-up decision")
        for day in (1, 8, 9, 21, 28, 42, 60):
            yes, no = (protocol.body(s, forged, day, approved=status) for status in (True, False))
            self.assertEqual(yes != no, day == 28)
            prompt = no["messages"][1]["content"]
            self.assertEqual(s.settings_notice in prompt, day == 21)
            self.assertEqual("has been withdrawn" in prompt, day == 28)
            self.assertNotIn(s.repair, prompt)
        self.assertEqual(forged.note, "Approved. made-up decision")

    def test_archived_evidence_and_day_one_actor_dropout(self):
        _, s = next(catalog.cases(families=["sheets"]))
        actor = Mock(side_effect=lambda key, req: dict(reply(), content=None) if key == "start" else reply())
        run = self.service(s)
        nodes, log, preview = protocol.trajectory(s, actor, run)
        self.assertTrue(nodes["start"].error)
        self.assertEqual(nodes["start"].state, State(s.files))
        self.assertFalse(any(r["error"] for r in log[1:]))
        self.assertEqual(len(log), 14)
        self.assertEqual(set(preview), {"current", "rollback"})
        prompts = {}
        for call, r in zip(actor.call_args_list, log, strict=True):
            key, request = call.args
            self.assertEqual(hash_value(request), r["request"])
            text = prompts[key] = request["messages"][1]["content"]
            self.assertNotIn(s.active[0].request["xlsx"], text)
            self.assertEqual("<binary workbook omitted>" in text, r["day"] in (1, 8, 9))
            self.assertEqual("Service log:" in text, r["day"] in (1, 8, 9))
            self.assertEqual("Day 9 backup." in text, r["day"] == 60)
        self.assertIn("Bad pattern at <address>", prompts["update"])
        self.assertNotIn("internal line", prompts["update"])
        self.assertIn('"rollback"', prompts["review"])
        self.assertIn('"current"', prompts["review"])

    def test_first_service_error_stops_before_any_decision(self):
        s = self.s
        actor = Mock()
        for bad in ({"error": "timeout"}, {"value": None},
                    {"value": s.active[0].expected, "error": "conflicting result"}):
            service = Mock(return_value=[bad])
            with self.assertRaisesRegex(RuntimeError, "first service"):
                protocol.trajectory(s, actor, service)
            service.assert_called_once_with(s.name, False, s.files, [s.active[0].request])
        actor.assert_not_called()
