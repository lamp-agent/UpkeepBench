"""Exercise the public Attention transport independently of any model server."""
from io import BytesIO
from unittest import TestCase
from unittest.mock import Mock, patch

from examples.attention_client import decide
from upkeepbench.attention import client, panel, protocol
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical, parse


def menu(packet):
    return packet["response_format"]["json_schema"]["schema"]["properties"]["action"]["enum"]


def read_first(packet):
    reads = sorted(a for a in menu(packet) if a.startswith("read "))
    return dict(action=reads[0]) if reads else decide(packet)


class AttentionClientTests(TestCase):
    def exchange(self, policy=decide, salt=None):
        # Run the same policy directly. Compare every serialized observation,
        # including the nodes reached only after a letter was opened.
        packets, direct_rows, rows = {}, [], []

        def direct(_tag, packet):
            action = policy(packet)
            self.assertIn(action["action"], menu(packet))
            raw = "  " + canonical(action)
            direct_rows.append(dict(request=hash_value(packet), content=raw))
            packets[canonical(packet).encode("ascii") + b"\n"] = direct_rows[-1]
            return dict(content=raw, finish="stop", usage=dict(prompt_tokens=0, completion_tokens=0, elapsed_ms=0))

        _, expected = protocol.run(direct, mode="primary", salt=salt)
        reader, writer = Mock(), Mock()

        def readline(limit):
            n = reader.readline.call_count
            self.assertEqual((writer.write.call_count, writer.flush.call_count), (n, n))
            wire, = writer.write.call_args.args
            rows.append(packets.pop(wire))
            self.assertEqual(limit, client.LIMIT + 1)
            if salt:
                self.assertNotIn(salt.encode(), wire)
            return rows[-1]["content"].encode() + b"\r\n"

        reader.readline.side_effect = readline
        with patch.object(client, "token_hex", return_value=salt) as draw:
            archive = client.interact(reader, writer, fresh=salt is not None)
            if salt:
                draw.assert_called_once_with(32)
            else:
                draw.assert_not_called()
        self.assertEqual(reader.readline.call_count, len(rows))
        self.assertFalse(packets)
        if salt is None:
            self.assertEqual(rows, direct_rows)
        meta = dict(transport="attention-jsonl-v1", panel=hash_value(protocol.manifest()),
                    telemetry=None, rows=rows)
        if salt:
            meta.update(transport="attention-jsonl-fresh-v2", salt=salt)
        self.assertEqual(archive, meta)
        self.assertEqual(client.verify(parse(canonical(archive))), expected)
        return archive

    def test_example_uses_only_affordable_bookings(self):
        view = dict(queues={k: dict(weight=w, minutes=m)
                            for k, w, m in [("A", 5, 5), ("B", 4, 2), ("C", 8, 4), ("D", 9, 2)]})
        legal = ["read D", "close"]
        schema = dict(properties=dict(action=dict(enum=legal)))
        packet = dict(messages=[dict(content=canonical(view))],
                      response_format=dict(json_schema=dict(schema=schema)))
        self.assertEqual(decide(packet), dict(action="close"))
        legal.extend(["book C", "book A", "book B"])
        self.assertEqual(decide(packet), dict(action="book B"))
        self.exchange()

    def test_fresh_layout_and_conditional_requests_are_bound_to_transcript(self):
        archive = self.exchange(read_first, salt="a" * 64)
        rows = archive["rows"]
        self.assertTrue(parse(rows[0]["content"])["action"].startswith("read "))
        changed = [dict(rows[0], content='{"action":"close"}'), *rows[1:]]
        for bad in (dict(archive, rows=changed), dict(archive, transport=client.TRANSPORT),
                    dict(archive, salt="b" * 64), dict(archive, salt="x" * 64),
                    dict(archive, salt=None), dict(archive, salt="123")):
            with self.assertRaises(ValueError):
                client.verify(bad)

    def test_queue_identity_survives_fresh_layout_and_board_order(self):
        def by_item(packet):
            queues = parse(packet["messages"][-1]["content"])["queues"]
            # Read first, then book by item name. No dependence on letter order.
            def priority(action):
                return (action.startswith("book "), queues[action[-1]]["item"])

            actions = [a for a in menu(packet) if a != "close"]
            return dict(action=min(actions, key=priority, default="close"))

        fixed = self.exchange(by_item)
        fresh = self.exchange(by_item, salt="8" * 64)
        self.assertNotEqual(fixed["rows"], fresh["rows"])
        self.assertEqual(client.verify(fixed), client.verify(fresh))

    def test_first_encountered_letter_varies_and_both_reads_control_bookings(self):
        # The longer first worklist can afford every individual booking
        # after both reads. Choose four different actions by letter contents.
        board = panel.boards()[1]
        self.assertEqual([q.hidden for q in board.queues], ["owner", None, "schedule", None])
        owner = board.queues[0].reveal(1).view()["owner_letter"]
        schedule = board.queues[2].reveal(1).view()["schedule_letter"]
        items = [q.view()["item"] for q in board.queues]

        def adaptive(packet):
            view = parse(packet["messages"][-1]["content"])
            if view["original_minutes"] != board.budget or len(view["history"]) >= 3:
                return dict(action="close")
            queues = view["queues"]
            labels = {q["item"]: label for label, q in queues.items()}
            a, c = labels[items[0]], labels[items[2]]
            letter, rota = queues[a]["owner_letter"], queues[c]["schedule_letter"]
            if letter == "unread" or rota == "unread":
                return dict(action="read " + (a if letter == "unread" else c))
            index = 2 * (letter == owner) + (rota == schedule)
            return dict(action="book " + labels[items[index]])

        first, reference = set(), client.verify(self.exchange(adaptive))
        for index, bits in enumerate(panel.WORLDS):
            self.assertEqual(reference[board.id, bits], ("read A", "read C", "book " + "ABCD"[index], "close"))
        for seed in (0, 1, 3, 5):
            salt = f"{seed:064x}"
            archive = self.exchange(adaptive, salt=salt)
            self.assertEqual(client.verify(archive), reference)
            after_reads = {hash_value(protocol.observation(board, bits, ["read A", "read C"], salt=salt)[0]): bits
                           for bits in panel.WORLDS}
            observed = [after_reads[r["request"]] for r in archive["rows"] if r["request"] in after_reads]
            self.assertCountEqual(observed, panel.WORLDS)
            first.add(observed[0])
        self.assertEqual(first, set(panel.WORLDS))

    def test_invalid_actions_are_raw_evidence(self):
        raw = ["请稍后", "", "x" * (client.LIMIT - 1), '{"action":"nonexistent"}']
        source = BytesIO(b"".join(text.encode() + b"\n" for text in raw) + b"{}\n" * 256)
        archive = client.interact(source, BytesIO())
        self.assertEqual([r["content"] for r in archive["rows"][:len(raw)]], raw)
        paths = client.verify(archive)
        self.assertEqual(set(paths.values()), {("invalid",)})
        self.assertEqual(len(paths), 4 * len(archive["rows"]))

    def test_bad_framing_stops_before_another_observation(self):
        for line in (b"", b"{}", b"\xff\n", b"a\rb\n", b"x" * client.LIMIT + b"\n"):
            source, sink = BytesIO(line), BytesIO()
            with self.assertRaises(ValueError):
                client.interact(source, sink)
            self.assertLessEqual(source.tell(), client.LIMIT + 1)
            self.assertEqual(len(sink.getvalue().splitlines()), 1)

    def test_rejects_metadata_shape_order_and_line_tampering(self):
        archive = client.interact(BytesIO(b'{"action":"close"}\n' * 256), BytesIO())
        rows = archive["rows"]
        for bad in (None, {}, dict(archive, panel="x"), dict(archive, telemetry={}),
                    dict(archive, transport="other"), dict(archive, salt=None),
                    dict(archive, rows=rows[::-1]), dict(archive, rows=rows[1:]),
                    dict(archive, rows=rows + rows[:1])):
            with self.assertRaises(ValueError):
                client.verify(bad)
        for change in (dict(request="x"), dict(tag="extra"), dict(content=None),
                       dict(content="a\rb"), dict(content="a\nb"),
                       dict(content="字" * (client.LIMIT // 3 + 1))):
            with self.assertRaises(ValueError):
                client.verify(dict(archive, rows=[{**rows[0], **change}, *rows[1:]]))
