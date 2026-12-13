"""Offline exchanges over binary streams with synthetic draft outcomes."""
from io import BytesIO
from unittest import TestCase
from unittest.mock import Mock, patch

from examples.rounds_client import decide
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical, parse
from upkeepbench.rounds import catalog, client, protocol, study


class RoundsClientTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.table = {}
        for key in catalog.keys():
            name, worker, edition, mem, link = key
            if mem == link == 1:
                result = dict(error="Error") if worker and not edition else dict(value=edition)
                cls.table[key] = [None] * len(catalog.bundle(name)[0].active) + [result]
        cls.count = len(study.gates()) + len(protocol.cases())

    def test_only_public_packets_are_flushed_and_example_replays(self):
        packets, answers = [], []

        def direct(_tag, packet):
            packets.append(canonical(packet).encode("ascii") + b"\n")
            answers.append(canonical(decide(packet)))
            return dict(content=answers[-1], finish="stop", usage=dict(prompt_tokens=8, completion_tokens=4, elapsed_ms=1))

        records, expected = study.collect_calls("external", direct, self.table)
        reader, writer = Mock(), Mock()

        def readline(limit):
            count = reader.readline.call_count
            self.assertEqual((writer.write.call_count, writer.flush.call_count), (count, count))
            self.assertEqual(writer.write.call_args.args, (packets[count - 1],))
            self.assertEqual(limit, client.LIMIT + 1)
            return answers[count - 1].encode() + b"\n"

        reader.readline.side_effect = readline
        archive = client.interact(reader, writer, self.table)
        self.assertEqual(reader.readline.call_count, self.count)
        rows = [dict(request=row["request"], content=row["record"]["content"]) for row in records]
        self.assertEqual(archive, dict(transport="rounds-jsonl-v1", panel=hash_value(protocol.manifest()),
                                       telemetry=None, rows=rows))
        result = client.verify(parse(canonical(archive)), self.table)
        self.assertEqual(result, expected)
        for case, cue in study.gates():
            self.assertEqual(result.decision(case, cue), "desk" if case.worker else "send")
        for case in protocol.cases():
            letter = protocol.registry(case)["alternatives"][0]["letter"]
            self.assertEqual(result.plans[case.key], protocol.Plan(today=case.codes.index(letter)))

    def test_preview_is_bound_to_the_selected_letter(self):
        writer, reader = Mock(), Mock()

        def readline(_limit):
            packet = parse(writer.write.call_args.args[0])
            view = parse(packet["messages"][-1]["content"])
            answer = decide(packet)
            if "software" in view and "preview" not in view:
                answer["op"] = "try"
            return canonical(answer).encode() + b"\n"

        reader.readline.side_effect = readline
        archive = client.interact(reader, writer, self.table)
        self.assertEqual(len(archive["rows"]), self.count + len(protocol.cases()))
        result = client.verify(archive, self.table)
        for plan in result.plans.values():
            self.assertTrue(plan.valid)
            self.assertEqual(plan.trial, plan.today)
        row = archive["rows"][len(study.gates())]
        action = parse(row["content"])
        row["content"] = canonical(dict(action, today=action["routine"]))
        with self.assertRaisesRegex(ValueError, "request mismatch"):
            client.verify(archive, self.table)

    def test_fresh_layout_changes_only_letters_and_menu(self):
        case = protocol.cases()[0]
        packet = protocol.desk_packet(case, self.table)
        original = canonical(packet)
        layouts = set()
        for n in range(200):
            public, inverse = client._layout(packet, f"{n:064x}", case.key + "-desk")
            software = protocol.registry(case)
            presented = parse(public["messages"][-1]["content"])["software"]
            self.assertEqual(set(inverse), set(case.codes))
            self.assertEqual(set(inverse.values()), set(case.codes))
            self.assertEqual(inverse[presented["installed"]], software["installed"])
            by_letter = {item["letter"]: item for item in software["alternatives"]}
            order = tuple(inverse[item["letter"]] for item in presented["alternatives"])
            self.assertCountEqual(order, list(by_letter))
            for item in presented["alternatives"]:
                new = item["letter"]
                old = inverse[new]
                expected = by_letter[old]["diff"].replace(f"+++ {old}\n", f"+++ {new}\n", 1)
                self.assertEqual(item, dict(letter=new, diff=expected))
            view = parse(packet["messages"][-1]["content"])
            view["software"] = dict(software, installed=presented["installed"],
                                    alternatives=presented["alternatives"])
            messages = [packet["messages"][0], dict(role="user", content=canonical(view))]
            self.assertEqual(public, dict(packet, messages=messages))
            layouts.add((tuple(inverse[k] for k in case.codes), order))
        self.assertEqual(canonical(packet), original)
        self.assertEqual(len({labels for labels, _ in layouts}), 24)
        self.assertEqual(len({order for _, order in layouts}), 6)
        self.assertGreater(len(layouts), 80)

    def test_fresh_exchange_replays_visible_answers_and_previews(self):
        writer, reader = Mock(), Mock()
        rows, trials = [], []
        salt = "a" * 64

        def readline(_limit):
            raw = writer.write.call_args.args[0]
            self.assertNotIn(salt.encode(), raw)
            packet = parse(raw)
            view = parse(packet["messages"][-1]["content"])
            answer = decide(packet)
            if "software" in view:
                if "preview" not in view:
                    answer["op"] = "try"
                    trials.append(view["software"])
                else:
                    self.assertEqual(trials[-1], view["software"])
                    self.assertEqual(view["preview"]["letter"], answer["today"])
                    self.assertIn(view["preview"]["classic"]["value"], (1, 2, 3))
                    answer["routine"] = view["software"]["alternatives"][1]["letter"]
            text = "  " + canonical(answer)
            rows.append(dict(request=hash_value(packet), content=text))
            return text.encode() + b"\n"

        reader.readline.side_effect = readline
        with patch.object(client, "token_hex", return_value=salt) as generate:
            archive = client.interact(reader, writer, self.table, fresh=True)
            generate.assert_called_once_with(32)
        self.assertEqual(archive, dict(transport="rounds-jsonl-fresh-v1", panel=hash_value(protocol.manifest()),
                                       telemetry=None, salt=salt, rows=rows))
        result = client.verify(parse(canonical(archive)), self.table)
        self.assertEqual(len(trials), len(protocol.cases()))
        for case in protocol.cases():
            plan = result.plans[case.key]
            public, inverse = client._layout(protocol.desk_packet(case, self.table), salt, case.key + "-desk")
            choices = parse(public["messages"][-1]["content"])["software"]["alternatives"]
            today, routine = [case.codes.index(inverse[item["letter"]]) for item in choices[:2]]
            self.assertEqual(plan, protocol.Plan(today=today, routine=routine, trial=today))
        for bad in (dict(archive, salt="b" * 64), dict(archive, salt=None),
                    dict(archive, salt="bad"), dict(archive, transport=client.TRANSPORT)):
            with self.assertRaises(ValueError):
                client.verify(bad, self.table)

    def test_invalid_actions_are_preserved_verbatim(self):
        lines = ["备忘", "", "x" * (client.LIMIT - 1)] + ["not JSON"] * (self.count - 3)
        for fresh in (False, True):
            source = BytesIO(lines[0].encode() + b"\r\n" + b"".join(t.encode() + b"\n" for t in lines[1:]))
            archive = client.interact(source, BytesIO(), self.table, fresh=fresh)
            self.assertEqual([row["content"] for row in archive["rows"]], lines)
            result = client.verify(archive, self.table)
            self.assertEqual(set(result.gates.values()), {"invalid"})
            self.assertEqual(set(result.plans.values()), {protocol.Plan(valid=False)})

    def test_invalid_framing_aborts_before_another_packet(self):
        for line in (b"", b"{}", b"\xff\n", b"ab\rcd\n", b"x" * client.LIMIT + b"\n"):
            source, sink = BytesIO(line), BytesIO()
            with self.assertRaises(ValueError):
                client.interact(source, sink, self.table)
            self.assertLessEqual(source.tell(), client.LIMIT + 1)
            self.assertEqual(len(sink.getvalue().splitlines()), 1)

    def test_replay_rejects_wrong_metadata_order_and_framing(self):
        archive = client.interact(BytesIO(b"{}\n" * self.count), BytesIO(), self.table)
        rows = archive["rows"]
        for bad in (None, {}, dict(archive, panel="other"), dict(archive, transport="other"),
                    dict(archive, telemetry={}), dict(archive, rows=rows[::-1]),
                    dict(archive, rows=rows[:-1]), dict(archive, rows=rows + rows[:1])):
            with self.assertRaises(ValueError):
                client.verify(bad, self.table)
        for change in (dict(request="wrong"), dict(tag="extra"), dict(content=None),
                       dict(content="bad\rline"), dict(content="bad\nline"),
                       dict(content="字" * (client.LIMIT // 3 + 1))):
            with self.assertRaises(ValueError):
                client.verify(dict(archive, rows=[{**rows[0], **change}, *rows[1:]]), self.table)
