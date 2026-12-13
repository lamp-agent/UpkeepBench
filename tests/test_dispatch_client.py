"""Offline exchange tests with the public ledger and in-memory binary streams."""
from io import BytesIO
from unittest import TestCase
from unittest.mock import Mock

from examples.dispatch_client import decide
from upkeepbench.dispatch import client, study
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical, parse


class DispatchClientTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ledger = study.load()[1]

    def test_public_requests_are_flushed_once_and_replay_both_arms(self):
        requests, answers = [], []

        def direct(_tag, body):
            requests.append(canonical(body).encode("ascii") + b"\n")
            text = canonical(decide(body))
            answers.append(text)
            return dict(content=text, finish="stop", usage=dict(prompt_tokens=8, completion_tokens=4, elapsed_ms=1))

        _, expected = study.collection("external", direct, self.ledger)
        writer, reader = Mock(), Mock()

        def readline(limit):
            count = reader.readline.call_count
            self.assertEqual((writer.write.call_count, writer.flush.call_count), (count, count))
            self.assertEqual(writer.write.call_args.args, (requests[count - 1],))
            self.assertEqual(limit, client.LIMIT + 1)
            return answers[count - 1].encode() + b"\n"

        reader.readline.side_effect = readline
        archive = client.interact(reader, writer, self.ledger)
        self.assertEqual(archive["transport"], "dispatch-jsonl-v1")
        self.assertIsNone(archive["telemetry"])
        self.assertEqual(archive["rows"], [dict(request=hash_value(parse(body)), content=text)
                                           for body, text in zip(requests, answers, strict=True)])
        first, returns = client.verify(parse(canonical(archive)), self.ledger)
        self.assertEqual((len(first), len(returns)), (24, 96))
        self.assertEqual(len(requests), len(set(requests)))
        self.assertLess(len(requests), 2 * (len(first) + len(returns)))
        for actual, reference in zip((first, returns), expected, strict=True):
            self.assertEqual(actual.keys(), reference.keys())
            for key, session in actual.items():
                self.assertEqual(vars(session), vars(reference[key]))
                self.assertEqual((session.calls, len(session.opened), session.error), (2, 3, ""))
                self.assertEqual(session.end, session.start)
        for (name, side, arm, _), session in returns.items():
            saved = first[name, side].saved
            self.assertEqual(len(saved), 5)
            self.assertEqual(session.info["saved_note"], saved if arm == "own" else "")

    def test_invalid_actions_are_saved_verbatim_and_end_the_session(self):
        note = '{"op":"commit", "ids":[], "note":"备忘"}'
        lines = [note, "", "x" * (client.LIMIT - 1)] + ["not JSON"] * 120
        source = BytesIO(note.encode() + b"\r\n" + b"".join(t.encode() + b"\n" for t in lines[1:]))
        archive = client.interact(source, BytesIO(), self.ledger)
        rows = archive["rows"]
        self.assertEqual([row["content"] for row in rows], lines[:len(rows)])
        first, returns = client.verify(archive, self.ledger)
        self.assertEqual(sum(s.saved == "备忘" for s in first.values()), 2)
        for task in (*first.values(), *returns.values()):
            self.assertEqual(task.calls, 1)
            self.assertEqual(bool(task.error), not task.saved)

    def test_invalid_framing_aborts_without_another_prompt(self):
        for line in (b"", b"{}", b"\xff\n", b"ab\rcd\n", b"x" * client.LIMIT + b"\n"):
            source, sink = BytesIO(line), BytesIO()
            with self.assertRaises(ValueError):
                client.interact(source, sink, self.ledger)
            self.assertLessEqual(source.tell(), client.LIMIT + 1)
            self.assertEqual(len(sink.getvalue().splitlines()), 1)

    def test_replay_rejects_wrong_metadata_order_and_changed_observations(self):
        source = BytesIO(b'{"op":"commit","ids":[],"note":""}\n' * 120)
        archive = client.interact(source, BytesIO(), self.ledger)
        rows = archive["rows"]
        for bad in (None, {}, dict(archive, panel="other"), dict(archive, transport="other"),
                    dict(archive, telemetry={}), dict(archive, rows=rows[::-1]),
                    dict(archive, rows=rows[:-1]), dict(archive, rows=rows + rows[:1])):
            with self.assertRaises(ValueError):
                client.verify(bad, self.ledger)
        for change in (dict(request="wrong"), dict(tag="extra"), dict(content=None),
                       dict(content="bad\rline"), dict(content="bad\nline"),
                       dict(content="字" * (client.LIMIT // 3 + 1)),
                       dict(content='{"op":"commit","ids":[],"note":"different"}')):
            with self.assertRaises(ValueError):
                client.verify(dict(archive, rows=[{**rows[0], **change}, *rows[1:]]), self.ledger)
