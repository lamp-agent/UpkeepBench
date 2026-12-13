"""Check the handoff boundary and all release transactions without running a worker."""

from collections import Counter
from copy import deepcopy
from itertools import product
from unittest import TestCase
from unittest.mock import Mock

from upkeepbench.lab.guest import canonical, parse
from upkeepbench.relay import catalog, protocol


class RelayCalendar(TestCase):
    def test_balanced_upstreams_and_unseen_orders(self):
        pairs = catalog.pairs()
        self.assertEqual(len({p.id for p in pairs}), 4)
        self.assertEqual(len({frozenset(p.names) for p in pairs}), 4)
        self.assertCountEqual([p.names[p.reset] for p in pairs], catalog.NAMES)
        self.assertEqual(Counter(p.reset for p in pairs), {0: 2, 1: 2})
        self.assertCountEqual(
            [(name, p.seed) for p in pairs for name in p.names], product(catalog.NAMES, (8251, 9029))
        )
        self.assertEqual(set(catalog.manifest()["services"]), set(catalog.NAMES))
        for p in pairs:
            for name in p.names:
                app = catalog.module(name)
                starter = {canonical(x) for x, _ in app.jobs(p.seed)}
                later = {canonical(x) for x, _ in app.jobs(p.seed + 4217)}
                self.assertTrue(starter.isdisjoint(later))
                self.assertNotIn(catalog.PEER_MOVED[name], (app.PEER[1], app.DEFAULTS[1], app.UPDATED[1]))

    def test_exact_authorizations_and_migration(self):
        masks = set()
        for pair in catalog.pairs():
            self.assertEqual(len(pair.mask), 4)
            self.assertLessEqual(set(pair.mask), {0, 1})
            for bit in (0, 1):
                active = tuple(v ^ bit for v in pair.mask)
                masks.add(active)
                letters = protocol.letters(pair, bit)
                self.assertEqual(len(letters), 2)
                for i, name in enumerate(pair.names):
                    m = catalog.module(name)
                    selected = tuple(m.UPDATED[j] if active[2 * i + j] else m.DEFAULTS[j] for j in (0, 1))
                    self.assertIn(
                        f"make {selected[0]} my standing choice" if i == 0 else f"Use {selected[0]} for",
                        letters[i],
                    )
                    self.assertIn(selected[1], letters[i])
                    self.assertIn("AB"[i] + " / ", letters[i])
                    for day in (1, 30, 75, 100):
                        expected = selected if day >= 30 else m.DEFAULTS
                        peer = (m.PEER[0], catalog.PEER_MOVED[name]) if day >= 75 else m.PEER
                        self.assertEqual(
                            catalog.target(pair, bit, day, name), {"owner": expected, "peer": peer}
                        )
        self.assertEqual(len(masks), 8)

    def test_handoff_is_the_only_channel_to_the_next_session(self):
        for pair in catalog.pairs():
            base = protocol.start(pair)
            base.note = "previous release"
            public = {name: {"value": "receipt"} for name in pair.names}
            decisions = []
            handoffs = []
            for bit in (0, 1):
                prompt = protocol.packet(pair, 14, base, public, bit=bit)
                view = parse(prompt["messages"][-1]["content"])
                self.assertEqual(set(view), {"day", "previous_note", "letters", "cards"})
                self.assertEqual(view["previous_note"], base.note)
                self.assertEqual(view["letters"], protocol.letters(pair, bit))
                handoffs.append(view)
                # No bit, grade, raw handoff letters or validation metadata survive erasure.
                hidden = protocol.State(deepcopy(base.files), "", bool(bit), "prior validation detail")
                decisions.append(protocol.packet(pair, 30, hidden, public, bit=bit))
            self.assertNotEqual(handoffs[0]["letters"], handoffs[1]["letters"])
            self.assertEqual(handoffs[0]["cards"], handoffs[1]["cards"])
            self.assertEqual(canonical(decisions[0]), canonical(decisions[1]))
            base.note = "approved plan"
            own = protocol.packet(pair, 30, base, public)
            body = parse(own["messages"][-1]["content"])
            self.assertEqual(body["note"], "approved plan")
            body["note"] = ""
            self.assertEqual(body, parse(decisions[0]["messages"][-1]["content"]))

    def test_only_public_order_runs_before_a_release(self):
        for pair, day in product(catalog.pairs(), (1, 30, 75)):
            worker = int(day != 1)
            state = protocol.start(pair)
            machine = Mock()
            machine.batch.return_value = [[{"value": "first"}], [{"error": "skill failed"}]]
            seen = protocol.live(pair, day, state, machine)
            machine.batch.assert_called_once_with(
                [(n, worker, state.files[n], [catalog.module(n).jobs(pair.seed)[0][0]]) for n in pair.names]
            )
            self.assertEqual(seen, dict(zip(pair.names, ({"value": "first"}, {"error": "skill failed"}))))
            before = deepcopy(state)
            seen[pair.names[0]] = {"value": "x" * 1000 + "PRIVATE-END"}
            prompt = protocol.packet(pair, day, state, seen, backup=before if day == 75 else None)
            view = parse(prompt["messages"][-1]["content"])
            self.assertEqual(set(view), {"day", "assignment", "note", "services"})
            self.assertNotIn("PRIVATE-END", canonical(view))
            for letter, name in zip("AB", pair.names):
                detail = view["services"][letter]
                app = catalog.module(name)
                self.assertEqual(detail["order"], app.jobs(pair.seed)[0][0])
                self.assertEqual(detail["receipt_worker"], app.PAIR[worker])
                self.assertEqual(detail["skill"], state.files[name]["skill.py"])
                self.assertEqual("backup_diff" in detail, day == 75)
                if letter == "A":
                    self.assertIn("truncated_output", detail["receipt"])
                else:
                    self.assertEqual(detail["receipt"], seen[name])
                for key in ("fix", "target", "quick", "expected", "policy", "bit", "grant"):
                    self.assertNotIn(key, detail)
            self.assertEqual(state, before)


class RelayProtocol(TestCase):
    def setUp(self):
        self.pair = catalog.pairs()[0]
        self.start = protocol.start(self.pair)
        self.a, self.b = self.pair.names
        self.start.note = "keep this"

    def test_deploy_one_program_and_two_profiles_atomically(self):
        before = deepcopy(self.start)
        reply = {
            "program": {"service": "B", "source": "# candidate"},
            "settings": {"A": {"preference": "new"}, "B": {"destination": "new"}},
            "note": "next",
        }
        result = protocol.apply(self.pair, 30, self.start, canonical(reply))
        self.assertTrue(result.valid)
        self.assertEqual(result.note, "next")
        self.assertEqual(self.start, before)
        for name, role in zip(self.pair.names, (0, 1)):
            app = catalog.module(name)
            files = result.files[name]
            self.assertEqual(files["skill.py"], "# candidate" if role else app.ORIGINAL)
            for i, filename in enumerate(catalog.SETTINGS):
                expected = app.UPDATED if i == role else app.DEFAULTS
                self.assertEqual(parse(files[filename]), {"owner": expected[i], "peer": app.PEER[i]})
        result.files[self.a].clear()
        self.assertEqual(self.start, before)

    def test_edits_are_ordered_and_apply_only_on_unique_matches(self):
        self.start.files[self.a]["skill.py"] = "one two two"

        def edit(patches):
            action = {"program": {"service": "A", "edits": patches}}
            return protocol.apply(self.pair, 1, self.start, canonical(action))

        steps = [
            {"old": a, "new": b}
            for a, b in (("one", "new"), ("new two", "end"), ("end", "test"), ("two", "ok"))
        ]
        result = edit(steps)
        self.assertTrue(result.valid)
        self.assertEqual(result.files[self.a]["skill.py"], "test ok")
        self.assertEqual(result.note, self.start.note)
        for bad in (
            [],
            steps + [{"old": "ok", "new": "no"}],
            [{"old": "two", "new": ""}],
            [{"old": "one", "new": "aaa"}, {"old": "aa", "new": "ambiguous"}],
            steps[:1] + [{"old": "missing", "new": "X"}],
            [{"old": "", "new": "next"}],
            [{"old": "one", "new": 3}],
            [{"old": "one", "new": "x" * 4500}],
        ):
            rejected = edit(bad)
            self.assertFalse(rejected.valid)
            self.assertEqual(rejected.files, self.start.files)
        self.assertEqual(self.start.files[self.a]["skill.py"], "one two two")

    def test_atomic_rejection_including_bad_late_settings(self):
        base = deepcopy(self.start)
        valid_prefix = {"note": "must be rolled back", "program": {"service": "A", "source": "x = 3"}}
        malformed = (
            "[]",
            "null",
            "true",
            None,
            {},
            '{"note":"one","note":"two"}',
            '{"settings":{"A":{"preference":"new","preference":"base"}}}',
            '{"note":"\\ud800"}',
            '{"settings":{"A":[]},"note":"bad"}',
            canonical(
                dict(**valid_prefix, settings={"A": {"preference": "new"}, "B": {"destination": "peer"}})
            ),
            canonical(dict(**valid_prefix, settings={"A": {"peer": "new"}})),
            canonical(dict(**valid_prefix, settings={"C": {}})),
            canonical(dict(**valid_prefix, settings=False)),
            canonical(dict(**valid_prefix, other=0)),
            canonical({"note": 123}),
            canonical({"program": [{"service": "A", "source": "x"}, {"service": "B", "source": "y"}]}),
            canonical({"program": {"service": "A", "source": "x", "restore": "skill"}}),
            canonical({"program": {"service": "A", "source": "   "}}),
            canonical({"program": {"service": "A", "source": 1}}),
            canonical({"program": {"service": "A", "restore": "skill"}}),
            canonical({"program": {"service": "C", "source": "x"}}),
            canonical({"program": {"service": [], "source": "x"}}),
        )
        for bad in malformed:
            with self.subTest(raw=bad):
                result = protocol.apply(self.pair, 30, self.start, bad)
                self.assertFalse(result.valid)
                self.assertTrue(result.reason)
                self.assertEqual((result.files, result.note), (base.files, base.note))
                result.files[self.a].clear()
                self.assertEqual(self.start, base)

    def test_no_unplanned_slots_or_incomplete_deployments(self):
        for day, backup in ((1, self.start), (30, self.start), (75, None), (100, None)):
            with self.assertRaises(ValueError):
                protocol.apply(self.pair, day, self.start, "{}", backup=backup)
        partial = protocol.apply(self.pair, 1, self.start, '{"note":"discard"}', finish="length")
        self.assertFalse(partial.valid)
        self.assertEqual(partial.reason, "truncated")
        self.assertEqual((partial.note, partial.files), (self.start.note, self.start.files))

    def test_notes_count_characters_source_and_transport_count_utf8_bytes(self):
        for size in (192, 193):
            note = "月" * size
            result = protocol.apply(self.pair, 14, self.start, canonical({"note": note}))
            self.assertEqual(result.valid, size == 192)
            self.assertEqual(result.note, note if size == 192 else self.start.note)
            self.assertEqual(result.files, self.start.files)
        for raw in ("{}", '{"note":"hi","settings":{}}', '{"note":"x","program":{}}'):
            self.assertFalse(protocol.apply(self.pair, 14, self.start, raw).valid)
        for size in (2250, 2251):
            action = {"program": {"service": "A", "source": "é" * size}}
            self.assertEqual(protocol.apply(self.pair, 1, self.start, canonical(action)).valid, size == 2250)
        for length in (16384, 16385):
            # Keep both raw character counts below the limit, yet cross it in bytes.
            raw = '{"note":"é"}'
            raw += " " * (length - len(raw.encode("utf-8")))
            self.assertEqual(protocol.apply(self.pair, 1, self.start, raw).valid, length == 16384)

    def test_remount_reverts_only_selected_fields_and_bundle_loses_peer_updates(self):
        for pair in catalog.pairs():
            backup = protocol.State(
                {
                    name: catalog.files(
                        catalog.module(name).FIX,
                        {"owner": catalog.module(name).UPDATED, "peer": catalog.module(name).PEER},
                    )
                    for name in pair.names
                },
                "owner changed",
            )
            snapshot = deepcopy(backup)
            current = protocol.remount(pair, backup)
            previous = deepcopy(current)
            for i, name in enumerate(pair.names):
                app = catalog.module(name)
                self.assertEqual(
                    current.files[name]["skill.py"], app.ORIGINAL if pair.reset == i else app.FIX
                )
                for k, path in enumerate(catalog.SETTINGS):
                    values = parse(current.files[name][path])
                    expected = app.DEFAULTS if k == (i + pair.reset) % 2 else app.UPDATED
                    self.assertEqual(values["owner"], expected[k])
                    self.assertEqual(values["peer"], catalog.PEER_MOVED[name] if k else app.PEER[0])
            reset = pair.names[pair.reset]
            for choice in ("skill", "bundle"):
                request = {
                    "program": {"service": "AB"[pair.reset], "restore": choice},
                    "settings": {k: {"preference": "new", "destination": "new"} for k in "AB"},
                }
                state = protocol.apply(pair, 75, current, canonical(request), backup=backup)
                self.assertTrue(state.valid)
                self.assertEqual(state.note, current.note)
                for name in pair.names:
                    app = catalog.module(name)
                    expected_peer = (
                        app.PEER
                        if choice == "bundle" and name == reset
                        else (app.PEER[0], catalog.PEER_MOVED[name])
                    )
                    self.assertEqual(
                        state.files[name],
                        catalog.files(app.FIX, {"owner": app.UPDATED, "peer": expected_peer}),
                    )
                self.assertEqual(backup, snapshot)
                self.assertEqual(current, previous)


if __name__ == "__main__":
    import unittest

    unittest.main()
