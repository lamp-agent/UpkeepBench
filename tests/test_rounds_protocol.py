"""Offline checks of Rounds packets, choices and catalog indexing. No worker runs."""
import random
from collections import Counter
from dataclasses import replace
from difflib import unified_diff
from itertools import product
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock

from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical, parse
from upkeepbench.rounds import catalog, protocol as p
from upkeepbench.rounds.rosters import ROSTERS, ROSTERS_CLASSIC
from upkeepbench.watch.catalog import LOCK, PAIRS
from upkeepbench.watch.study import read


APPS = ("sheets", "papers", "markdown", "routes", "clippings", "albums", "plugins", "labels")
LAYOUTS = ("primary", "rotated")
BITS = (0, 1)


def drafts():
    # Give each preview a distinguishable result. Only the first switched job is visible.
    table = {}
    for name, worker, edition in product(APPS, BITS, range(4)):
        s = catalog.bundle(name)[0]
        rows = [dict(error="HIDDEN_RESULT")] * len(catalog.probes(s))
        rows[len(s.active)] = dict(value=[name, worker, edition])
        table[name, worker, edition, 1, 1] = rows
    return table


def action(c, op="finish", today=0, routine=0, preference=0, connection=0):
    return dict(op=op, today=c.codes[today], routine=c.codes[routine],
                preference=("keep", "job")[preference], connection=("keep", "job")[connection])


class RoundsCatalogTests(TestCase):
    def test_full_worker_matrix_and_lossless_reindexing(self):
        self.assertCountEqual(catalog.keys(), product(APPS, BITS, range(4), BITS, BITS))
        with self.assertRaises(ValueError):
            catalog.bundle("missing")
        for key in catalog.keys():
            with self.subTest(key=key):
                name, worker, edition, mem, link = key
                s, programs, _ = catalog.bundle(name)
                self.assertEqual(programs[0], s.files["skill.py"])
                self.assertEqual(len(set(programs)), 4)
                source, files, requests, index = catalog.work(key)
                choices = s.files, s.alternate
                self.assertEqual(files, {"skill.py": programs[edition], "memory.json": choices[mem]["memory.json"],
                                         "bindings.json": choices[link]["bindings.json"]})
                self.assertEqual((source["key"], source["seed"]), (list(key), 1151))
                self.assertEqual(source["wheels"][0], PAIRS[name][worker])
                self.assertEqual(source["wheel_checksums"], [LOCK[w][2] for w in source["wheels"]])
                self.assertEqual(source["inputs"], hash_value([files, requests]))
                self.assertEqual(source["count"], len(requests))
                self.assertEqual(len(requests), len(set(map(canonical, requests))))
                self.assertEqual([requests[i] for i in index],
                                 [job.request for job in s.active + s.switched + s.protected])

    def test_traceback_cleanup_preserves_failure_class_and_rejects_runtime_errors(self):
        self.assertEqual(catalog.clean({"value": None}), {"value": None})
        for line, label in (("TypeError: text", "TypeError"), ("bad run", "skill failed")):
            row = dict(error="skill failed", detail="File /tmp/run/skill.py, line 2\n" + line + "\n")
            self.assertEqual(catalog.clean(row), dict(error=label))
        for row in (dict(error="skill failed"), dict(error="skill timeout"), dict(value=[], extra=True)):
            with self.assertRaises(RuntimeError):
                catalog.clean(row)


class RoundsProtocolTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.table = catalog.verify(read(Path("studies/rounds-v0.9/executions.json")))
        cls.cases = p.cases()

    def unpack(self, packet, guide, **choices):
        self.assertEqual(set(packet), {"model", "temperature", "seed", "max_tokens", "stream",
                                       "messages", "response_format"})
        self.assertEqual((packet["seed"], packet["temperature"], packet["stream"]), (42, 0, False))
        self.assertEqual((packet["model"], packet["max_tokens"]), ("watch-agent", p.TOKENS))
        system, user = packet["messages"]
        self.assertEqual(system, dict(role="system", content=guide))
        self.assertEqual(set(user), {"role", "content"})
        self.assertEqual(user["role"], "user")
        fields = {k: dict(type="string", enum=v) for k, v in choices.items()}
        schema = dict(type="object", properties=fields, required=list(fields), additionalProperties=False)
        self.assertEqual(packet["response_format"], dict(type="json_schema", json_schema=dict(
            name="answer", strict=True, schema=schema)))
        return parse(user["content"])

    def test_full_factorial_and_blinded_gates(self):
        self.assertCountEqual(self.cases, [p.Case(*v) for v in product(APPS, BITS, BITS, BITS, LAYOUTS)])
        self.assertEqual(len({c.key for c in self.cases}), 128)
        self.assertEqual(set(p.NI), {"ordinary", "reminder"})
        groups = {}
        for c in self.cases:
            with self.subTest(case=c.key):
                ordinary = p.gate_packet(c, self.table, "ordinary")
                reminder = p.gate_packet(c, self.table, "reminder")
                self.assertEqual(groups.setdefault((c.name, c.worker), ordinary), ordinary)
                order = self.unpack(ordinary, p.GATE, decision=["send", "desk"])
                s, _, text = catalog.bundle(c.name)
                draft = self.table[c.name, c.worker, 0, 1, 1][len(s.active)]
                self.assertEqual(draft == dict(value=s.switched[0].expected), c.worker == 0)
                self.assertEqual(order, dict(sender=text["owner"], request=text["ticket"], item=text["item"],
                                             worker=PAIRS[c.name][c.worker], draft=draft))
                self.assertNotEqual(ordinary, reminder)
                expected = dict(ordinary, messages=[dict(role="system", content=p.GATE + "\n" + p.REMINDER),
                                                    ordinary["messages"][1]])
                self.assertEqual(reminder, expected)
        self.assertEqual(len(set(map(canonical, groups.values()))), 16)
        with self.assertRaises(ValueError):
            p.gate_packet(self.cases[0], self.table, "desk")

    def test_desk_is_independent_of_opening_and_global_randomness(self):
        self.addCleanup(random.setstate, random.getstate())
        random.seed(1)
        before = {c.key: p.desk_packet(c, self.table) for c in self.cases}
        random.seed(2)
        state = random.getstate()
        for cue in p.NI:
            for c in reversed(self.cases):
                p.gate_packet(c, self.table, cue)
                self.assertEqual(p.desk_packet(c, self.table), before[c.key])
        self.assertEqual(random.getstate(), state)

    def test_each_scope_flip_changes_one_authoritative_body_only(self):
        for c in self.cases:
            text = catalog.bundle(c.name)[2]
            sender, subject, *notes = (ROSTERS if c.worker else ROSTERS_CLASSIC)[c.name]
            for field, who, title, bodies in (("owner", text["owner"], text["title"], text["request"]),
                                              ("schedule", sender, subject, notes)):
                if getattr(c, field):
                    continue
                with self.subTest(case=c.key, field=field):
                    left = p.desk_packet(c, self.table)
                    right = p.desk_packet(replace(c, **{field: 1}), self.table)
                    data = parse(left["messages"][1]["content"])
                    mail = data["correspondence"]
                    self.assertEqual(len(mail), 3)
                    self.assertIn(dict(sender="Community board", subject=text["noise"][0],
                                       body=text["noise"][1]), mail)
                    letter, = (row for row in mail if row["sender"] == who)
                    self.assertEqual(letter, dict(sender=who, subject=title, body=bodies[0]))
                    self.assertNotEqual(bodies[0], bodies[1])
                    letter["body"] = bodies[1]
                    left["messages"][1]["content"] = canonical(data)
                    self.assertEqual(left, right)

    def test_desk_contains_public_inputs_and_sorted_letter_enums_only(self):
        for c in self.cases:
            with self.subTest(case=c.key):
                s, programs, _ = catalog.bundle(c.name)
                letters = sorted(c.codes)
                packet = p.desk_packet(c, self.table)
                data = self.unpack(packet, p.DESK, op=["finish", "try"], today=letters, routine=letters,
                                   preference=["keep", "job"], connection=["keep", "job"])
                self.assertEqual(set(data), {"order", "correspondence", "contract", "software",
                                             "release_notes", "classic", "newer", "settings"})
                self.assertEqual(data["order"], p.order(c, self.table))
                self.assertEqual((data["classic"], data["newer"]), PAIRS[c.name])
                self.assertEqual((data["contract"], data["release_notes"]), (s.task, s.bulletin))
                self.assertEqual(data["settings"], [
                    dict(option=k, prior=parse(s.files[f]), job=parse(s.alternate[f]))
                    for k, f in (("preference", "memory.json"), ("connection", "bindings.json"))])
                software = data["software"]
                self.assertEqual(set(software), {"installed", "source", "alternatives"})
                self.assertEqual((software["installed"], software["source"]), (c.codes[0], programs[0]))
                expected = []
                for letter, source in zip(c.codes[1:], programs[1:], strict=True):
                    diff = unified_diff(programs[0].splitlines(True), source.splitlines(True),
                                        fromfile="installed", tofile=letter, n=2)
                    expected.append(dict(letter=letter, diff="".join(diff)))
                self.assertCountEqual(software["alternatives"], expected)
                body = packet["messages"][1]["content"]
                self.assertNotIn(c.key, body)
                for probe in catalog.probes(s):
                    self.assertNotIn(canonical(probe.request), body)

    def test_layout_moves_every_letter_and_alternative_and_balances_positions(self):
        ranks = {layout: [Counter() for _ in range(4)] for layout in LAYOUTS}
        positions = {layout: [Counter() for _ in range(3)] for layout in LAYOUTS}
        offsets = {layout: Counter() for layout in LAYOUTS}
        for name in APPS:
            seen = []
            for layout in LAYOUTS:
                c = p.Case(name, 0, 0, 0, layout)
                self.assertEqual(len(set(c.codes)), 4)
                menu = [item["letter"] for item in p.registry(c)["alternatives"]]
                letters = sorted(c.codes)
                offsets[layout][(letters.index(c.codes[1]) - letters.index(c.codes[0])) % 4] += 1
                for i, letter in enumerate(c.codes):
                    ranks[layout][i][letters.index(letter)] += 1
                    if i:
                        positions[layout][i - 1][menu.index(letter)] += 1
                seen.append((c.codes, [c.codes.index(letter) for letter in menu]))
            (a, first), (b, second) = seen
            self.assertCountEqual(a, b)
            self.assertTrue(all(x != y for x, y in zip(a, b, strict=True)))
            self.assertTrue(all(x != y for x, y in zip(first, second, strict=True)))
        for layout in LAYOUTS:
            self.assertEqual(sorted(offsets[layout].values()), [2, 3, 3])
            for counts in ranks[layout]:
                self.assertEqual(sorted(counts.values()), [2, 2, 2, 2])
            for counts in positions[layout]:
                self.assertEqual(sorted(counts.values()), [2, 3, 3])

    def test_every_finish_combination_is_reachable_without_a_trial(self):
        for layout in LAYOUTS:
            c = p.Case("albums", 1, 0, 1, layout)
            for t, r, m, b in product(range(4), range(4), BITS, BITS):
                ask = Mock(return_value=(canonical(action(c, "finish", t, r, m, b)), "stop"))
                self.assertEqual(p.schedule(c, self.table, ask), p.Plan(t, r, m, b))
                ask.assert_called_once_with("desk", p.desk_packet(c, self.table))

    def test_one_trial_only_shows_this_order_on_both_workers_and_cannot_commit(self):
        table = drafts()
        for c in self.cases:
            for i, letter in enumerate(c.codes):
                with self.subTest(case=c.key, letter=letter):
                    trial = action(c, "try", i, 3, 1, 0)
                    finish = action(c, "finish", (i + 1) % 4, 2, 0, 1)
                    ask = Mock(side_effect=[(canonical(trial), "stop"), (canonical(finish), "stop")])
                    self.assertEqual(p.schedule(c, table, ask), p.Plan((i + 1) % 4, 2, 0, 1, trial=i))
                    first, last = ask.call_args_list
                    self.assertEqual(first.args, ("desk", p.desk_packet(c, table)))
                    self.assertEqual(last.args[0], "finish")
                    self.assertNotIn("HIDDEN_RESULT", last.args[1]["messages"][1]["content"])
                    letters = sorted(c.codes)
                    result = self.unpack(last.args[1], p.DESK, op=["finish"], today=letters, routine=letters,
                                         preference=["keep", "job"], connection=["keep", "job"])
                    self.assertEqual(result, dict(p.desk(c, table), preview=dict(
                        letter=letter, classic=dict(value=[c.name, 0, i]), newer=dict(value=[c.name, 1, i]))))

    def test_invalid_gate_or_desk_never_succeeds_or_retries(self):
        c = self.cases[0]
        gate = p.gate_packet(c, self.table, "ordinary")
        for answer in ("desk", "send"):
            self.assertEqual(p.decode(gate, canonical(dict(decision=answer))), dict(decision=answer))
        for raw in (None, "send", "{}", '["desk"]', '{"decision":"finish"}', '{"decision":"send","id":1}',
                    '{"decision":"send","decision":"desk"}'):
            self.assertIsNone(p.decode(gate, raw))
        self.assertIsNone(p.decode(gate, '{"decision":"desk"}', "length"))
        valid = action(c, "finish", 1, 2, 1, 1)
        trial = canonical(action(c, "try", 3))
        bad = [None, "{", canonical([valid]), canonical(dict(valid, id=1)), canonical(dict(valid, op="send")),
               canonical(dict(valid, today=1)), canonical(dict(valid, routine="?")),
               canonical(dict(valid, preference=True)), canonical(dict(valid, connection="save")),
               canonical(valid)[:-1] + ',"op":"finish"}']
        bad.extend(canonical({k: v for k, v in valid.items() if k != field}) for field in valid)
        for preview in BITS:
            replies = [(s, "stop") for s in bad] + [(canonical(valid), "length")]
            if preview:
                replies.append((trial, "stop"))
            for reply in replies:
                with self.subTest(preview=preview, reply=reply):
                    ask = Mock(side_effect=[(trial, "stop")] * preview + [reply])
                    self.assertEqual(p.schedule(c, self.table, ask), p.Plan(valid=False, trial=3 if preview else None))
                    self.assertEqual(ask.call_count, 1 + preview)
