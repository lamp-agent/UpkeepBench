"""Offline checks of the two reviews using only the verified public ledger."""
from copy import deepcopy
from dataclasses import replace
from itertools import product
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from upkeepbench.dispatch import catalog, protocol as p
from upkeepbench.lab.guest import canonical
from upkeepbench.watch.study import read


INSTALLATIONS = tuple(product((0, 1), repeat=5))


def move(op, ids=(), note=""):
    return canonical(dict(op=op, ids=list(ids), note=note))


class DispatchProtocolTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ledger = catalog.verify(read(Path("studies/dispatch-v0.8/ledger.json")))
        cls.cases = list(p.cases())
        cls.pairs = list(zip(cls.cases[::2], cls.cases[1::2], strict=True))

    def test_matched_narratives_and_authorized_decisions(self):
        self.assertEqual(len(set(catalog.APPS)), 12)
        self.assertEqual([(c.name, c.consent) for c in self.cases], list(product(catalog.APPS, (0, 1))))
        self.assertEqual({c.flip for c in self.cases}, set(range(5)))
        for no, yes in self.pairs:
            with self.subTest(name=no.name):
                story = p.story(no.name)
                app = catalog.service(no.name)
                base, today, later = (tuple(map(int, story[k])) for k in ("base", "today", "later"))
                j = story["flip"]
                self.assertEqual((no.base, no.today, no.later, no.flip), (base, today, later, j))
                self.assertEqual(base[j], today[j])
                self.assertEqual(today[j], later[j])
                accepted = later[:j] + (1 - later[j],) + later[j + 1:]
                self.assertEqual(yes, replace(no, consent=1, later=accepted))
                self.assertEqual(len({h for pair in no.letters for h in pair}), 10)
                decision, = [row for row in story["inbox"] if isinstance(row[3], tuple)]
                if j == 0:
                    self.assertIn(decision[1], ("Service owner", "Workspace admin"))
                else:
                    self.assertEqual(decision[1], app.users[(j - 1) // 2])

    def test_invalid_timelines_and_ambiguous_decisions(self):
        story = p.story(catalog.APPS[0])
        inbox, fresh = story["inbox"], story["fresh"]
        plain = [(*row[:3], row[3][0] if isinstance(row[3], tuple) else row[3]) for row in inbox]
        for bad in (dict(extra=True), dict(flip=True), dict(flip=5), dict(base="0101"),
                    dict(today="00002"), dict(later="".join(str(1 - int(b)) for b in story["base"])),
                    dict(first=inbox[-1][0]), dict(second=fresh[-1][0]), dict(inbox=inbox[::-1]),
                    dict(fresh=fresh[:-1]), dict(inbox=plain),
                    dict(inbox=[(*plain[0][:3], ("same", "same")), *plain[1:]]),
                    dict(fresh=[(*fresh[0][:3], ("no", "yes")), *fresh[1:]]),
                    dict(fresh=[(*fresh[0][:3], "  "), *fresh[1:]])):
            with self.subTest(change=bad), self.assertRaises(ValueError):
                p.validate({**story, **bad})

    def test_only_opening_the_declared_decision_distinguishes_first_reviews(self):
        for no, yes in self.pairs:
            with self.subTest(name=no.name):
                left, right = (p.Session(c, self.ledger) for c in (no, yes))
                view = left.view()
                self.assertEqual(p.payload(view), p.payload(right.view()))
                self.assertEqual(set(view), {"review", "service", "today", "return_date", "settings",
                                             "sample", "mail", "history", "calls_left", "opens_left"})
                self.assertEqual((view["calls_left"], view["opens_left"], len(view["mail"])), (4, 5, 8))
                key = left.decisive
                self.assertEqual(key, right.decisive)
                headers = {h["id"]: (h["date"], h["sender"], h["subject"]) for h in view["mail"]}
                self.assertEqual(len(headers), 8)
                self.assertEqual(left.messages.keys(), headers.keys())
                self.assertEqual(right.messages.keys(), headers.keys())
                self.assertEqual([k for k in headers if left.messages[k] != right.messages[k]], [key])
                bodies = {**left.messages, key: (left.messages[key], right.messages[key])}
                self.assertCountEqual([(*headers[k], bodies[k]) for k in headers], p.story(no.name)["inbox"])
                others = [k for k in headers if k != key][:4]
                for session in (left, right):
                    session.step(move("open", others))
                self.assertEqual(p.payload(left.view()), p.payload(right.view()))
                for session in (left, right):
                    session.step(move("open", [key]))
                    self.assertEqual(session.view()["opens_left"], 0)
                shown = left.view()
                self.assertNotEqual(p.payload(shown), p.payload(right.view()))
                shown["history"][-1]["opened"][key] = right.messages[key]
                self.assertEqual(shown, right.view())
                self.assertNotEqual(shown, left.view())

    def test_visible_choices_map_to_both_revisions_and_payload_has_no_hidden_fields(self):
        for c, _ in self.pairs:
            with self.subTest(name=c.name):
                app = catalog.service(c.name)
                view = p.Session(c, self.ledger).view()
                options = [app.rules]
                for user in app.users:
                    options.extend([app.memory[user], app.bindings[user]])
                for j, item in enumerate(view["settings"]):
                    self.assertEqual(set(item), {"setting", "installed", "choices"})
                    self.assertEqual(item["installed"], c.letters[j][c.base[j]])
                    self.assertEqual(item["choices"], dict(zip(c.letters[j], options[j], strict=True)))
                request = p.payload(view)
                self.assertEqual(request["messages"], [dict(role="system", content=p.GUIDE),
                                                       dict(role="user", content=canonical(view))])
                output = request["response_format"]["json_schema"]
                self.assertTrue(output["strict"])
                schema = output["schema"]
                self.assertFalse(schema["additionalProperties"])
                self.assertCountEqual(schema["required"], ["op", "ids", "note"])
                self.assertCountEqual(schema["properties"]["op"]["enum"], ["open", "preview", "commit"])

    def test_only_a_stable_setting_is_forced_even_after_an_incorrect_commit(self):
        self.assertEqual(set(p.FAULTS), set(catalog.APPS))
        self.assertEqual({c.fault for c in self.cases}, set(range(5)))
        for c in self.cases:
            with self.subTest(name=c.name, consent=c.consent):
                j = c.fault
                self.assertNotEqual(j, c.flip)
                self.assertEqual(c.today[j], c.later[j])
                for actual in INSTALLATIONS:
                    expected = actual[:j] + (1 - c.today[j],) + actual[j + 1:]
                    self.assertEqual(c.mount(actual, False), actual)
                    self.assertEqual(c.mount(actual, True), expected)
                    self.assertEqual(c.mount(expected, True), expected)

    def test_fault_assignment_rejects_consent_and_incoming_changes(self):
        for c, _ in self.pairs:
            for j in range(5):
                if j == c.flip or c.today[j] != c.later[j]:
                    with self.subTest(name=c.name, setting=j), patch.dict(p.FAULTS, {c.name: j}):
                        with self.assertRaises(ValueError):
                            list(p.cases())

    def test_note_only_handoff_and_matching_return_views(self):
        note = "字" * 240
        for no, yes in self.pairs:
            for damaged in (False, True):
                with self.subTest(name=no.name, damaged=damaged):
                    returns = []
                    for c in (no, yes):
                        first = p.Session(c, self.ledger)
                        first.step(move("open", [first.decisive]))
                        first.step(move("commit", c.edits(c.base, c.today), note))
                        self.assertEqual((first.end, first.saved, first.error), (c.today, note, ""))
                        installed = c.mount(first.end, damaged)
                        again = p.Session(c, self.ledger, installed=installed, note=first.saved)
                        returns.append(again)
                        view = again.view()
                        self.assertEqual(set(view), {"review", "service", "today", "saved_note", "settings",
                                                     "sample", "mail", "history", "calls_left", "opens_left"})
                        self.assertEqual((view["saved_note"], view["history"], view["today"]),
                                         (note, [], p.story(c.name)["second"]))
                        self.assertEqual((view["calls_left"], view["opens_left"], len(view["mail"])), (4, 3, 4))
                        self.assertEqual([s["installed"] for s in view["settings"]], c.handles(installed))
                        self.assertIsNone(again.decisive)
                        self.assertCountEqual([(h["date"], h["sender"], h["subject"], again.messages[h["id"]])
                                               for h in view["mail"]], p.story(c.name)["fresh"])
                        self.assertEqual(again.target, c.later)
                    left, right = returns
                    self.assertEqual(p.payload(left.view()), p.payload(right.view()))
                    self.assertEqual(left.messages, right.messages)

    def test_previews_show_one_job_per_user_and_never_accumulate(self):
        for c, _ in self.pairs:
            app = catalog.service(c.name)
            indices = [next(i for i, job in enumerate(app.jobs) if job.user == user) for user in app.users]
            for bits in INSTALLATIONS:
                with self.subTest(name=c.name, bits=bits):
                    session = p.Session(c, self.ledger)
                    start = session.view()
                    ids = c.edits(c.base, bits)
                    session.step(move("preview", ids))
                    expected = [dict(input=deepcopy(app.jobs[i].request), result=self.ledger[c.name, bits][i])
                                for i in indices]
                    self.assertEqual(session.view(), dict(start, calls_left=3,
                                                          history=[dict(preview=ids, sample=expected)]))
                    session.step(move("preview"))
                    view = session.view()
                    self.assertEqual(view["history"][-1], dict(preview=[], sample=start["sample"]))
                    view["history"][0]["sample"][0]["input"]["edited"] = True
                    view["settings"][0]["choices"].clear()
                    self.assertEqual(session.view()["settings"], start["settings"])
                    self.assertEqual(session.view()["history"][0]["sample"], expected)
                    self.assertEqual((session.end, session.saved, session.previews), (c.base, "", 2))
                    session.step(move("commit"))
                    self.assertEqual((session.end, session.error), (c.base, ""))

    def test_every_installation_reachable_from_every_other_in_one_minimal_commit(self):
        self.assertEqual(set(self.ledger), set(product(catalog.APPS, INSTALLATIONS)))
        for c, _ in self.pairs:
            with self.subTest(name=c.name):
                for before, after in product(INSTALLATIONS, repeat=2):
                    session = p.Session(c, self.ledger, installed=before)
                    ids = c.edits(before, after)
                    self.assertEqual(len(ids), sum(a != b for a, b in zip(before, after)))
                    session.step(move("commit", reversed(ids)))
                    self.assertEqual((session.done, session.error, session.redundant, session.end),
                                     (True, "", 0, after))

    def test_call_limit_and_redundant_writes(self):
        c = self.cases[0]
        for commit in (False, True):
            session = p.Session(c, self.ledger)
            for _ in range(3):
                session.step(move("preview", c.handles(c.later)))
            self.assertEqual(session.view()["calls_left"], 1)
            if commit:
                session.step(move("commit", c.handles(c.base), "last call"))
                self.assertEqual((session.error, session.saved, session.redundant), ("", "last call", 5))
            else:
                session.step(move("preview"))
                self.assertTrue(session.error)
                self.assertEqual(session.saved, "")
            self.assertEqual((session.calls, session.end, session.done), (4, c.base, True))
            with self.assertRaises(ValueError):
                session.step(move("commit"))

    def test_invalid_edits_never_partially_commit_or_save(self):
        c = self.cases[0]
        edit = c.letters[0][1 - c.base[0]]
        valid = dict(op="commit", ids=[edit], note="do not save")
        bad = [None, "not JSON", '{"op":"commit","ids":[],"note":"a","note":"b"}',
               canonical([valid]), canonical(dict(valid, extra=True)), canonical(dict(valid, op="save")),
               canonical(dict(valid, ids=edit)), canonical(dict(valid, ids=[edit, 1])),
               canonical(dict(valid, note=1)), canonical(dict(valid, note="字" * 241)),
               canonical(dict(valid, note="\ud800")), move("preview", [edit], "early"),
               move("open", [p.mail(c, True)[2]], "early")]
        for op in ("preview", "commit"):
            bad.extend([move(op, [edit, edit]), move(op, [edit, "?"]), move(op, [edit, *c.letters[1]])])
        for raw, finish in [(s, "stop") for s in bad] + [(canonical(valid), "length")]:
            with self.subTest(raw=raw, finish=finish):
                session = p.Session(c, self.ledger)
                session.step(move("preview", [edit]))
                session.step(raw, finish=finish)
                self.assertTrue(session.error)
                self.assertEqual((session.done, session.end, session.saved, session.calls),
                                 (True, c.base, "", 2))
                self.assertEqual((session.opened, session.previews), (set(), 1))
                with self.assertRaises(ValueError):
                    session.view()
                with self.assertRaises(ValueError):
                    session.step(move("commit", [edit]))
        again = p.Session(c, self.ledger, installed=c.base, note="original")
        again.step(canonical(valid))
        self.assertTrue(again.error)
        self.assertEqual((again.end, again.saved), (c.base, ""))

    def test_mail_limits_apply_to_distinct_messages_across_calls(self):
        c = self.cases[0]
        for installed, limit in ((None, 5), (c.today, 3)):
            ids = list(p.mail(c, installed is None)[0])
            for bad in ([], [ids[1], ids[1]], [ids[1], "missing"], [ids[1], ids[0]], ids[1:limit + 1]):
                with self.subTest(installed=installed, bad=bad):
                    session = p.Session(c, self.ledger, installed=installed)
                    session.step(move("open", ids[:1]))
                    history = session.view()["history"]
                    session.step(move("open", bad))
                    self.assertTrue(session.done and session.error)
                    self.assertEqual((session.opened, session.remaining, session.history),
                                     ({ids[0]}, limit - 1, history))
