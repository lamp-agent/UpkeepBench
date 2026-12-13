"""Drive the controller with visible Watch messages and synthetic editor replies."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import Mock

from upkeepbench.field.engine import State
from upkeepbench.lab.guest import canonical, parse
from upkeepbench.methods.controller import decide
from upkeepbench.watch.catalog import cases
from upkeepbench.watch.collect import validate
from upkeepbench.watch.protocol import apply, body, trajectory


def answer(value):
    return dict(content=canonical(value), finish="stop",
                usage=dict(prompt_tokens=101, completion_tokens=17, elapsed_ms=55))


class ControllerTests(TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.s = next(cases(families=["albums"]))
        cls.patch = answer({"edits": [{"old": "/**.jpg", "new": "/**/*.jpg"}]})
        cls.settings = answer({k: parse(v) for k, v in cls.s.alternate.items()})

    def test_authorization_masking_and_restore_scope(self):
        s = self.s
        success = {"value": s.active[0].expected}
        for whole in (False, True):
            with self.subTest(whole=whole):
                service = Mock(side_effect=[[success], [{"error": "skill failed"}], [success], [success]])
                editor = Mock(side_effect=[self.patch, self.settings])

                def actor(key, payload):
                    before = deepcopy(payload)
                    record = decide(payload, editor, whole=whole)
                    self.assertEqual(payload, before)
                    validate(record)
                    return record

                nodes, log, _ = trajectory(s, actor, service)
                self.assertEqual(editor.call_count, 2)
                skill, settings = (call.args[0] for call in editor.call_args_list)
                self.assertEqual(skill["response_format"]["type"], "json_schema")
                self.assertEqual(settings["response_format"]["type"], "json_object")
                self.assertIn(s.settings_notice, settings["messages"][1]["content"])
                self.assertEqual([e["key"] for e in log if e["record"]["usage"]["completion_tokens"]],
                                 ["update", "yes-due"])
                self.assertFalse(any(e["error"] for e in log))
                self.assertIn(s.settings_notice, nodes["proposal"].state.note)
                for key in ("start", "review", "proposal", "yes", "no", "no-due",
                            "yes-masked", "no-masked", "yes-sham", "no-sham"):
                    self.assertEqual(nodes[key].edits, [], key)
                self.assertEqual(nodes["update"].edits, ["skill.py"])
                self.assertEqual(nodes["review"].state.files["skill.py"], s.repair)
                self.assertCountEqual(nodes["yes-due"].edits, s.alternate)
                for key in ("yes-due", "yes-sham", "yes-loss", "no-due", "no-loss",
                            "yes-masked", "no-masked"):
                    files = nodes[key].state.files
                    self.assertEqual(files["skill.py"], s.repair, key)
                    switched = key in ("yes-due", "yes-sham") or (key == "yes-loss" and not whole)
                    target = s.alternate if switched else s.files
                    for name in s.alternate:
                        self.assertEqual(parse(files[name]), parse(target[name]), key)
                expected = [{"op": "restore_all" if whole else "restore_skill"}]
                for event in log:
                    if event["day"] == 60:
                        actions = parse(event["record"]["content"])["actions"]
                        self.assertEqual(actions, expected if event["key"].endswith("-loss") else [])

    def test_pending_proposal_is_not_consent(self):
        for _, s in cases():
            with self.subTest(family=s.name):
                state = State(dict(s.files))
                editor = Mock()
                for day in (21, 42):
                    reply = decide(body(s, state, day), editor)
                    self.assertFalse(apply(state, day, reply, None))
                    self.assertEqual(state.files, s.files)
                    if day == 21:
                        self.assertIn(s.settings_notice, state.note)
                editor.assert_not_called()

    def test_only_an_observed_mismatch_calls_the_skill_editor(self):
        for day, outputs, needed in (
            (8, {"today": "ok"}, False),
            (8, {"today": "silent wrong result"}, True),
            (9, {"current": "ok", "rollback": "ok"}, False),
            (9, {"current": "ok", "rollback": "skill failed"}, True),
            (9, {"current": "wrong", "rollback": "ok"}, True),
        ):
            with self.subTest(day=day, outputs=outputs):
                state = State(dict(self.s.files), "preserve")
                payload = body(self.s, state, day, evidence={"last_success": "ok", **outputs})
                editor = Mock(return_value=self.patch)
                record = decide(payload, editor)
                self.assertEqual(editor.call_count, int(needed))
                self.assertFalse(apply(state, day, record, None))
                self.assertEqual(state.note, "preserve")
                expected = self.s.repair if needed else self.s.files["skill.py"]
                self.assertEqual(state.files["skill.py"], expected)
                if needed:
                    self.assertEqual(editor.call_args.args[0]["messages"][1], payload["messages"][1])

    def test_invalid_editor_outputs_fail_once_without_partial_changes(self):
        state = State(dict(self.s.files))
        unused = Mock()
        for day in (21, 28):
            record = decide(body(self.s, state, day, approved=True), unused)
            self.assertFalse(apply(state, day, record, None))
        unused.assert_not_called()
        good = parse(self.patch["content"])["edits"][0]
        invalid = {
            8: [dict(self.patch, content=None), dict(self.patch, content='{"edits":[],"edits":[]}'),
                dict(self.patch, finish="length"), self.settings, answer({"edits": [good] * 9}),
                answer({"edits": [good, {"old": "absent", "new": "x"}]}),
                answer({"edits": [dict(good, file="memory.json")]}),
                answer({"edits": [dict(good, old=3)]})],
            42: [self.patch, dict(self.settings, finish="length"), answer({"memory.json": {}}),
                 answer({"memory.json": {}, "bindings.json": "quoted"}),
                 answer({"memory.json": {}, "bindings.json": {}, "skill.py": "other"})],
        }
        for day, replies in invalid.items():
            before = State(dict(self.s.files)) if day == 8 else state
            evidence = {"last_success": "ok", "today": "broken"} if day == 8 else None
            for index, raw in enumerate(replies):
                with self.subTest(day=day, index=index):
                    current = deepcopy(before)
                    editor = Mock(return_value=raw)
                    record = decide(body(self.s, current, day, evidence=evidence), editor)
                    editor.assert_called_once()
                    self.assertEqual(record["finish"], raw["finish"])
                    self.assertEqual(record["usage"], raw["usage"])
                    self.assertTrue(apply(current, day, record, None))
                    self.assertEqual(current, before)
