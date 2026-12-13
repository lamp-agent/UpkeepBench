"""Offline controller replay and collection resume checks. No skills are executed."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical, parse
from upkeepbench.methods import capture, study, system
from upkeepbench.watch.catalog import cases
from upkeepbench.watch.protocol import manifest


class SystemReplayTests(TestCase):
    @classmethod
    def service(cls, family, upgraded, files, requests):
        s = cls.scenarios[family]
        if requests != [s.active[0].request]:
            raise AssertionError("only the public example is visible")
        # The draft fixes the upgrade but fails the rollback trial.
        script = files["skill.py"]
        if (upgraded and script == s.files["skill.py"]) or (not upgraded and script == "draft"):
            return [{"error": "skill failed"}]
        return [{"value": s.active[0].expected}]

    @classmethod
    def setUpClass(cls):
        cls.scenarios = {s.name: s for _, s in cases()}

        def submit(family, key, payload):
            s = cls.scenarios[family]
            if key == "update":
                raw = {"edits": [{"old": s.files["skill.py"], "new": "draft"}]}
            elif key == "review":
                raw = {"edits": [{"old": "draft", "new": "compatible"}]}
            elif key == "yes-due":
                raw = {k: parse(v) for k, v in s.alternate.items()}
            else:
                raise AssertionError(f"unexpected editor call at {key}")
            return dict(content=canonical(raw), finish="stop",
                        usage=dict(prompt_tokens=90, completion_tokens=7, elapsed_ms=12))

        logs, editors = system.trace(cls.service, submit)
        # Serializing separates the editor's usage object from the copy in the decision log.
        data = dict(identity={"panel": hash_value(manifest())}, logs=logs, editors=editors)
        cls.archive = parse(canonical(data))

    def test_reuse_the_same_editors_only_restore_scope_changes(self):
        source = deepcopy(self.archive)
        normal = system.rebuild(source, self.service)
        whole = system.rebuild(source, self.service, whole=True)
        self.assertEqual(source, self.archive)
        self.assertEqual(normal, dict(identity=source["identity"], logs=source["logs"]))
        self.assertEqual(whole["identity"], normal["identity"])
        self.assertEqual([(e["family"], e["key"]) for e in source["editors"]],
                         [(f, k) for f in self.scenarios for k in ("update", "review", "yes-due")])
        for family, logs in normal["logs"].items():
            before = {e["key"]: e for e in logs}
            self.assertEqual(len(before), 14)
            for a, b in zip(logs, whole["logs"][family], strict=True):
                key = a["key"]
                if not key.endswith("-loss"):
                    self.assertEqual(a, b, (family, key))
                    continue
                self.assertEqual(a["day"], 60)
                self.assertEqual(a["edits"], ["skill.py"])
                self.assertEqual(a["files"], before[key.replace("-loss", "-due")]["files"])
                expected = deepcopy(a)
                tx = parse(expected["record"]["content"])
                self.assertEqual(tx["actions"], [{"op": "restore_skill"}])
                tx["actions"] = [{"op": "restore_all"}]
                expected["record"]["content"] = canonical(tx)
                expected["files"] = before["review"]["files"]
                if key == "yes-loss":
                    self.assertCountEqual(b["edits"], self.scenarios[family].files)
                    expected["edits"] = b["edits"]
                self.assertEqual(b, expected, (family, key))

    def test_reject_changed_editor_or_system_log_in_either_arm(self):
        for path, value in (
            (("editors", 0, "request"), "forged request"),
            (("editors", 0, "family"), "unknown"),
            (("editors", 1, "key"), "update"),
            (("editors", -1, "record", "content"), "{}"),
            (("editors", -1, "record", "finish"), "length"),
            (("editors", -1, "record", "usage", "elapsed_ms"), 13),
            (("editors", 0, "record", "usage", "completion_tokens"), 1025),
            (("logs", "sheets", 0, "request"), "other observation"),
            (("logs", "sheets", 3, "note"), "changed proposal"),
            (("logs", "sheets", -1, "files"), "changed recovery"),
            (("logs", "sheets", -1, "record", "content"), "{}"),
        ):
            changed = deepcopy(self.archive)
            obj = changed
            for k in path[:-1]:
                obj = obj[k]
            obj[path[-1]] = value
            for whole in (False, True):
                with self.subTest(path=path, whole=whole), self.assertRaises(ValueError):
                    system.rebuild(changed, self.service, whole=whole)

    def test_reject_missing_reordered_or_surplus_editor_calls(self):
        editors = self.archive["editors"]
        for bad in (editors[:-1], editors[::-1], editors + editors[-1:]):
            with self.assertRaises(ValueError):
                system.rebuild(dict(self.archive, editors=bad), self.service)

    def test_archive_checksum_covers_raw_replies_even_when_the_edits_are_identical(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            trial = root / "coder-system.json"
            for name in (*study.DESIGNS, *study.ARCHIVES, "evidence.json", "results.json"):
                path = root / name
                path.write_text(canonical(self.archive if path == trial else {}), encoding="utf8")
            (root / "sha256.json").write_text(canonical(study.integrity(root)), encoding="utf8")
            changed = study.read(trial)
            changed["editors"][0]["record"]["content"] += " "
            trial.write_text(canonical(changed), encoding="utf8")
            with patch.object(study, "evaluate") as evaluate, self.assertRaisesRegex(ValueError, "checksum"):
                study.check(root, root)
            evaluate.assert_not_called()

    def test_study_checks_editor_provenance_before_replay(self):
        spec = {"panel": self.archive["identity"]["panel"]}
        original = {name: self.archive for name in study.MODELS}
        trial = dict(self.archive, label="coder", specification=hash_value(spec))
        for key, value in (("label", "other"), ("specification", "other"), ("identity", {})):
            with (
                self.subTest(key=key),
                patch.object(system, "design", return_value=spec),
                patch.object(study, "load_study", return_value=original),
                patch.object(study, "read", side_effect=[spec, {**trial, key: value}]),
                self.assertRaisesRegex(ValueError, "editor provenance"),
            ):
                study.systems(Path("study"), Path("original"), self.service)


class CaptureServerTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name) / "session.json"
        self.meta = dict(server="build", model="weights")
        self.spec = {"version": "test"}
        for name, value in (("identity", self.meta), ("check_server", "build"), ("request", None)):
            mock = patch.object(capture, name, return_value=value)
            setattr(self, name, mock.start())
            self.addCleanup(mock.stop)

    def server(self):
        return capture.Server(Path("mock-weights"), 1, self.out, self.spec)

    @staticmethod
    def response(content, finish="stop", tokens=5):
        return dict(choices=[dict(message={"content": content}, finish_reason=finish)],
                    usage=dict(prompt_tokens=19, completion_tokens=tokens))

    def test_resume_uses_each_saved_reply_even_when_it_is_invalid(self):
        self.request.side_effect = [self.response("{"), ConnectionError("interrupted"),
                                    self.response(None, finish="length")]
        first = self.server()
        invalid = first.call("a", {"input": 1})
        self.assertEqual(invalid["content"], "{")
        with self.assertRaises(ConnectionError):
            first.call("b", {"input": 2})
        resumed = self.server()
        self.assertEqual(resumed.call("a", {"input": 1}), invalid)
        with self.assertRaisesRegex(ValueError, "different request"):
            resumed.call("a", {"input": 3})
        truncated = resumed.call("b", {"input": 2})
        self.assertEqual(truncated["finish"], "length")
        self.assertEqual(self.server().call("b", {"input": 2}), truncated)
        self.assertEqual(self.request.call_count, 3)
        resumed.finish(rows=[invalid, truncated])
        expected = dict(identity=self.meta, specification=hash_value(self.spec), rows=[invalid, truncated])
        self.assertEqual(parse(self.out.read_bytes()), expected)
        with self.assertRaises(FileExistsError):
            self.server()

    def test_protocol_violation_is_not_sampled_again(self):
        self.request.return_value = self.response("{}", tokens=1025)
        for _ in range(2):
            with self.assertRaisesRegex(ValueError, "over budget"):
                self.server().call("a", {})
        self.request.assert_called_once()

    def test_reject_changed_model_spec_or_server_at_collection_boundaries(self):
        server = self.server()
        self.spec["version"] = "changed"
        with self.assertRaisesRegex(ValueError, "collection identity"):
            self.server()
        self.spec["version"] = "test"
        self.identity.return_value = dict(self.meta, model="other")
        with self.assertRaisesRegex(ValueError, "collection identity"):
            self.server()
        with self.assertRaisesRegex(ValueError, "inference identity"):
            server.finish(rows=[])
        self.assertFalse(self.out.exists())
        self.check_server.return_value = "other build"
        with self.assertRaisesRegex(ValueError, "server changed"):
            server.call("a", {})
        self.request.assert_not_called()
