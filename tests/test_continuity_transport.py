"""Exercise public continuity exchanges and offline replay without a model or container."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from upkeepbench.continuity import catalog, client, collect, pilot, protocol, study
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical, parse


HOLD = canonical(dict(now="-----", after="-----"))


def record(content):
    usage = dict(prompt_tokens=30, completion_tokens=6, elapsed_ms=1)
    return dict(content=content, finish="stop", usage=usage)


class TransportTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sample = protocol.panel(sample=True)
        cls.prompts = {}

        def answer(tag, payload):
            cls.prompts[tag] = payload
            return record(canonical(dict(note=tag)) if tag.endswith("-write") else HOLD)

        cls.spec = {"models": {"large": "synthetic"}}
        identity = dict(model="synthetic", server="b1-f174553e1", context=8192, slots=1,
                        panel=hash_value(protocol.manifest()))
        cls.archive = dict(identity=identity, label="large", design=hash_value(cls.spec),
                           rows=collect.collection("large", answer))

    def test_writes_precede_restarts_and_swaps_reuse_exact_sibling_inputs(self):
        rows = self.archive["rows"]
        phases = [row["tag"].rsplit("-", 1)[1] for row in rows]
        self.assertEqual(phases[:64], ["write"] * 64)
        self.assertEqual(Counter(phases[64:]), {"note": 64, "history": 64, "erased": 32})
        self.assertEqual(len(self.prompts), 224)
        self.assertEqual(study.summarize_calls(rows), dict(calls=224, prompt_tokens=6720,
                                                          completion_tokens=1344, elapsed_ms=224))
        verified = collect.verify(self.archive, "large", self.spec)
        for row in rows:
            self.assertEqual(row["request"], hash_value(self.prompts[row["tag"]]))
            self.assertEqual(verified[row["tag"]], row["record"])
        for e in self.sample:
            pair = f"{e.family}-{e.pair}"
            own, twin = f"{pair}-{e.side}", f"{pair}-{1 - e.side}"
            self.assertEqual(self.prompts[own + "-write"], protocol.request(e, "write"))
            self.assertEqual(self.prompts[own + "-history"], protocol.request(e, "history"))
            self.assertEqual(self.prompts[own + "-note"], protocol.request(e, "note", own + "-write"))
            self.assertEqual(self.prompts[twin + "-note"], protocol.request(e, "note", twin + "-write"))
            self.assertEqual(self.prompts[pair + "-0-erased"], protocol.request(e, "note", ""))
            self.assertNotIn(pair + "-1-erased", self.prompts)

    def test_model_replay_rejects_changed_provenance_order_observations_and_usage(self):
        for path, value in (
            (("identity", "model"), "other"), (("design",), "changed"),
            (("rows", 0, "request"), "changed"), (("rows", 0, "record", "content"), '{"note":"other"}'),
            (("rows", 0, "record", "usage", "completion_tokens"), 193),
        ):
            bad = deepcopy(self.archive)
            obj = bad
            for k in path[:-1]:
                obj = obj[k]
            obj[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                collect.verify(bad, "large", self.spec)
        rows = self.archive["rows"]
        for bad in (rows[::-1], rows[:-1], rows + rows[:1]):
            with self.assertRaises(ValueError):
                collect.verify(dict(self.archive, rows=bad), "large", self.spec)

    def test_json_lines_are_flushed_public_bodies_and_preserve_raw_answers(self):
        lines = ['{"note":"备忘"}', "", "x" * (client.LIMIT - 1)] + ['{"note":"a"}'] * 61 + [HOLD] * 160
        incoming = BytesIO(b"".join(s.encode() + (b"\r\n" if not i else b"\n") for i, s in enumerate(lines)))
        outgoing = BytesIO()
        reader, writer = Mock(), Mock(wraps=outgoing)

        def readline(limit):
            count = reader.readline.call_count
            self.assertEqual((writer.write.call_count, writer.flush.call_count), (count, count))
            return incoming.readline(limit)

        reader.readline.side_effect = readline
        archive = client.interact(reader, writer)
        self.assertEqual(archive["transport"], "continuity-jsonl-v1")
        self.assertIsNone(archive["telemetry"])
        verified = client.verify(archive)
        self.assertEqual(len(verified), 224)
        for row, line, sent in zip(archive["rows"], lines, outgoing.getvalue().splitlines(), strict=True):
            self.assertEqual(set(row), {"tag", "request", "content"})
            self.assertEqual(verified[row["tag"]], dict(content=line, finish="stop"))
            self.assertEqual(sent, canonical(parse(sent)).encode())
            self.assertEqual(hash_value(parse(sent)), row["request"])
        answers = iter(lines)
        self.assertEqual(client.external(lambda tag, payload: next(answers)), archive)

    def test_external_framing_and_archive_alignment(self):
        for raw in (b"", b"{}", b"\xff\n", b"ab\rcd\n", b"x" * client.LIMIT + b"\n"):
            source = BytesIO(raw)
            with self.assertRaises(ValueError):
                client.interact(source, BytesIO())
            self.assertLessEqual(source.tell(), client.LIMIT + 1)
        for text in (None, "bad\nline", "bad\rline", "字" * (client.LIMIT // 3 + 1)):
            with self.assertRaises(ValueError):
                client.external(lambda tag, payload: text)
        archive = client.external(lambda tag, payload: '{"note":"x"}' if tag.endswith("-write") else HOLD)
        rows = archive["rows"]
        for bad in (dict(archive, panel="other"), dict(archive, telemetry={}), dict(archive, rows=rows[::-1]),
                    dict(archive, rows=rows[:-1]), dict(archive, rows=rows + rows[:1]),
                    dict(archive, rows=[dict(rows[0], request="other"), *rows[1:]]),
                    dict(archive, rows=[dict(rows[0], content='{"note":"changed"}'), *rows[1:]])):
            with self.assertRaises(ValueError):
                client.verify(bad)

    def test_study_checksums_cover_terminal_answers_before_grading(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for name in study.DATA:
                data = self.archive if name == "large" else {}
                (root / f"{name}.json").write_text(canonical(data), encoding="utf8")
            (root / "sha256.json").write_text(canonical(study.integrity(root)), encoding="utf8")
            changed = deepcopy(self.archive)
            changed["rows"][-1]["record"]["content"] = "{}"
            (root / "large.json").write_text(canonical(changed), encoding="utf8")
            with patch.object(study, "evaluate") as grade, self.assertRaisesRegex(ValueError, "checksum"):
                study.check(root)
            grade.assert_not_called()


class CollectionResumeTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name) / "large.json"
        self.weights = Path(folder.name) / "mock"
        self.weights.write_bytes(b"fixture")
        self.spec = {"models": {"large": sha256(b"fixture").hexdigest()}}
        self.pair = protocol.panel(sample=True)[:2]
        for name, mock in (("panel", Mock(side_effect=lambda sample: list(self.pair))),
                           ("check_server", Mock(return_value="b1-f174553e1")), ("complete", Mock())):
            guard = patch.object(collect, name, mock)
            guard.start()
            self.addCleanup(guard.stop)
            setattr(self, name, mock)

    @staticmethod
    def answer(content, tokens=5):
        return dict(choices=[dict(message={"content": content}, finish_reason="stop")],
                    usage=dict(prompt_tokens=50, completion_tokens=tokens))

    def acquire(self):
        collect.collect("large", 1, self.weights, self.out, self.spec)

    def test_resume_only_missing_calls_and_reject_changed_partial_request(self):
        self.complete.side_effect = [self.answer("{"), ConnectionError("interrupted"),
                                     self.answer('{"note":"ok"}'), *[self.answer(HOLD)] * 5]
        with self.assertRaises(ConnectionError):
            self.acquire()
        self.assertFalse(self.out.exists())
        file, = self.out.with_suffix(".partial").glob("*-write.json")
        original = file.read_bytes()
        file.write_text(canonical(dict(parse(original), request="changed")), encoding="utf8")
        with self.assertRaisesRegex(ValueError, "request differs"):
            self.acquire()
        self.assertEqual(self.complete.call_count, 2)
        file.write_bytes(original)
        self.acquire()
        self.assertEqual(self.complete.call_count, 8)  # Seven completed calls and one interruption.
        archive = parse(self.out.read_bytes())
        records = collect.verify(archive, "large", self.spec)
        self.assertEqual(len(records), 7)
        first = archive["rows"][0]["tag"]
        self.assertEqual(records[first]["content"], "{")
        requests = {row["tag"]: row["request"] for row in archive["rows"]}
        for e in self.pair:
            tag = f"{e.family}-{e.pair}-{e.side}-"
            note = "" if tag + "write" == first else "ok"
            self.assertEqual(requests[tag + "note"], hash_value(protocol.request(e, "note", note)))
        self.assertEqual(self.complete.call_args_list[1], self.complete.call_args_list[2])
        with self.assertRaises(FileExistsError):
            self.acquire()

    def test_cached_budget_violation_is_never_retried_or_relabelled(self):
        self.complete.return_value = self.answer("{}", tokens=193)
        for _ in range(2):
            with self.assertRaisesRegex(ValueError, "over budget"):
                self.acquire()
        self.spec["revision"] = "other"
        with self.assertRaisesRegex(ValueError, "changed collection"):
            self.acquire()
        self.complete.assert_called_once()
        self.assertFalse(self.out.exists())


class PilotTests(TestCase):
    def test_balanced_blind_batches_and_answer_binding(self):
        batches = list(pilot.packets())
        self.assertEqual(len(batches), 8)
        self.assertEqual([hash_value(body) for _, body, _ in batches], pilot.design()["inputs"])
        raw, seen = {}, []
        for key, public, episodes in batches:
            self.assertEqual(key, hash_value(public)[:16])
            self.assertCountEqual([e.family for e in episodes], catalog.APPS)
            messages = [protocol.request(e, "history")["messages"] for e in episodes]
            self.assertEqual(public, dict(instructions=messages[0][0]["content"],
                                          jobs=[m[1]["content"] for m in messages]))
            seen.extend((e.family, e.pair, e.side) for e in episodes)
            answers = []
            for e in episodes:
                now = protocol.minimal(e.cold["installed"], e.now)
                synced = protocol.overlay(e.now, e.cold["queued"])
                answers.append(canonical(dict(now=now, after=protocol.minimal(synced, e.future))))
            raw[key] = dict(request=hash_value(public), answers=answers)
        self.assertCountEqual(seen, [(e.family, e.pair, e.side) for e in protocol.panel(sample=True)])
        path = Path(__file__).resolve().parents[1] / "studies" / "continuity-v0.7" / "executions.json"
        table = catalog.verify(parse(path.read_bytes()))
        result = pilot.score(raw, table)
        self.assertEqual((result["history"]["strict"], result["history"]["both"]), (64, 32))
        self.assertEqual([(r["family"], r["pair"], r["side"]) for r in result["rows"]], seen)
        key = batches[0][0]
        answers = raw[key]["answers"]
        for edit in ({"request": "wrong"}, {"answers": answers[:-1]}, {"answers": answers + answers[:1]}):
            with self.assertRaises(ValueError):
                pilot.score({**raw, key: {**raw[key], **edit}}, table)
        del raw[key]
        with self.assertRaises(ValueError):
            pilot.score(raw, table)
