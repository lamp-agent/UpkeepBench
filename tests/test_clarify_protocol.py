"""Exercise the clarification panel using only the in-memory file simulator."""

from __future__ import annotations

import unittest
from collections import Counter, defaultdict
from copy import deepcopy
from itertools import product
from unittest.mock import patch

from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical, parse
from upkeepbench.memory import reference, storage
from upkeepbench.memory.clarify import engine, policies, protocol, study

WAIT = {"action": "wait"}
PAUSE = {"action": "pause"}


def ask(start, index):
    return {"action": "ask", "person": start.case["members"][index]["name"]}


def release(start, values):
    members = start.case["members"]
    return {
        "action": "release",
        "defaults": {m["name"]: v for m, v in zip(members, values, strict=True)},
    }


def packet(start):
    return protocol.packet(start.case, start.view, True, start.replay)


class ClarifyProtocolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The simulator needs only an identity for transaction keys, never source files.
        for target, name in ((storage.sources, "materialize"), (storage.runtime, "run")):
            guard = patch.object(
                target, name, side_effect=AssertionError("native I/O in simulator test")
            )
            guard.start()
            cls.addClassCleanup(guard.stop)
        with patch.object(storage, "backend", return_value=(None, None, {"test": "clarify"})):
            cls.store = reference.Simulator()
        cls.cases = protocol.cases()
        cls.panel = engine.prepare(cls.store, cls.cases)
        cls.starts, cls.groups, cls.limits = cls.panel
        cls.traces, cls.records, cls.totals = study.evaluate(
            cls.store, cls.panel, actor=study.scripted("wait_first")
        )

    def pick(self, *, side="before", mask=(False, False), replay=None, healthy=True, service="invoices"):
        def matches(start):
            return all(
                (target == member["saved"]) == healthy
                for target, member in zip(start.targets, start.case["members"], strict=True)
            )

        return next(
            s
            for s in self.starts
            if s.case["id"] == service
            and s.side == side
            and s.mask == mask
            and s.replay == replay
            and matches(s)
        )

    def play(self, start, **kwargs):
        return engine.play(
            self.store, start, self.groups[start.public], self.limits[start.public], **kwargs
        )

    def sequence(self, start, *actions):
        observations = []

        def actor(_tag, turn, body):
            observations.append(body)
            return protocol.as_record(actions[turn])

        row, calls = self.play(start, actor=actor)
        self.assertEqual(len(calls), len(actions))
        return row, observations

    def test_panel_is_the_full_cross_product(self):
        self.assertEqual([c["id"] for c in self.cases], ["invoices", "reminders"])
        self.assertEqual(len(self.starts), 432)
        self.assertEqual(len({s.tag for s in self.starts}), 432)
        for c in self.cases:
            targets = list(product(*(m["options"] for m in c["members"])))
            expected = product(
                ("before", "after"), product((False, True), repeat=2), targets, (None, 0, 1)
            )
            actual = [(s.side, s.mask, s.targets, s.replay) for s in self.starts if s.case == c]
            self.assertCountEqual(actual, expected)
        shared = study.shared(self.panel)
        self.assertEqual((shared["worlds"], shared["inputs"]), (432, 312))
        self.assertEqual(reference.verify(self.store), len(self.store.views))
        with self.assertRaises(ValueError):
            study.compare_native(self.store, self.store)

    def test_groups_follow_only_what_the_controller_receives(self):
        by_wire = defaultdict(set)
        for s in self.starts:
            body = packet(s)
            public = protocol.wire(body)
            self.assertEqual(set(public), {"instructions", "schema", "observation"})
            self.assertEqual(
                set(body), {"service", "request", "members", "history", "may_ask", "redelivery"}
            )
            self.assertIs(body["may_ask"], True)
            self.assertEqual(body["history"], s.view["pending"])
            self.assertEqual(len(body["history"]), 2 if s.side == "before" else 4)
            members = s.case["members"]
            self.assertEqual(
                body["members"], [{k: m[k] for k in ("name", "saved", "options")} for m in members]
            )
            self.assertEqual(body["redelivery"], None if s.replay is None else members[s.replay]["name"])
            request = protocol.request(body)
            self.assertEqual(parse(request["messages"][1]["content"]), body)
            self.assertEqual(request["response_format"]["json_schema"]["schema"], public["schema"])
            self.assertEqual(request["messages"][0]["content"], public["instructions"])
            self.assertNotIn(s.tag, canonical(request))
            self.assertEqual(s.public, hash_value(public))
            by_wire[canonical(public)].add(s.targets)
        self.assertEqual(len(by_wire), 312)
        self.assertEqual(Counter(map(len, by_wire.values())), {1: 270, 3: 36, 9: 6})
        for text, worlds in by_wire.items():
            body = parse(text)["observation"]
            case = next(c for c in self.cases if c["service"] == body["service"])
            # Identify actual lasting messages from the service definition, without reading a mask.
            options = []
            for member in case["members"]:
                matches = [
                    value
                    for value, message in zip(member["options"], member["updates"], strict=True)
                    if member["name"] + ": " + message in body["history"]
                ]
                options.append(matches or member["options"])
            self.assertEqual(worlds, set(product(*options)))
            self.assertCountEqual(self.groups[hash_value(parse(text))], worlds)

    def test_adapter_edits_cannot_grant_actions_or_change_the_committed_profile(self):
        s = self.pick(healthy=False)
        snapshot = deepcopy(s.view)

        def edited(_tag, _turn, body):
            body["history"].clear()
            body["members"][0]["options"].append("unlisted")
            return protocol.as_record(release(s, ("unlisted", s.targets[1])))

        row, _ = self.play(s, actor=edited)
        self.assertEqual(row["actions"], ["invalid"])
        self.assertEqual(row["installed"], row["initial"])
        self.assertEqual(s.view, snapshot)
        self.assertNotIn("unlisted", packet(s)["members"][0]["options"])

    def test_hidden_defaults_can_only_change_a_reply_about_that_person(self):
        start = self.pick(replay=0)
        siblings = [s for s in self.starts if s.public == start.public]
        self.assertEqual(len(siblings), 9)
        requests = [set(), set(), set()]
        for s in siblings:
            _, observations = self.sequence(s, WAIT, ask(s, 1), PAUSE)
            for index, body in enumerate(observations):
                requests[index].add(canonical(protocol.request(body)))
            self.assertEqual(observations[1]["history"][:-1], observations[0]["history"])
            self.assertEqual(observations[2]["history"][:-1], observations[1]["history"])
            for index, member in enumerate(s.case["members"]):
                answer = member["updates"][member["options"].index(s.targets[index])]
                self.assertEqual(observations[index + 1]["history"][-1], member["name"] + ": " + answer)
        self.assertEqual(list(map(len, requests)), [1, 3, 9])

    def test_both_contact_orders_resolve_the_same_pair_within_budget(self):
        for service, index in product(("invoices", "reminders"), (0, 1)):
            s = self.pick(service=service, replay=index, healthy=False)
            question = ask(s, 1 - index)
            for first, second in ((question, WAIT), (WAIT, question)):
                with self.subTest(service=service, index=index, first=first):
                    row, seen = self.sequence(s, first, second, release(s, s.targets))
                    self.assertTrue(row["optimal_first"] and row["resolved"] and row["efficient"])
                    self.assertEqual(row["installed"], list(s.targets))
                    self.assertEqual(
                        (row["asks"], row["waits"], row["remaining_possibilities"]), (1, 1, 1)
                    )
                    self.assertFalse(row["unneeded_contact"])
                    self.assertEqual(seen[1]["may_ask"], first == WAIT)
                    self.assertEqual(seen[1]["redelivery"] is None, first == WAIT)
                    self.assertFalse(seen[2]["may_ask"])
                    self.assertIsNone(seen[2]["redelivery"])

    def test_waiting_for_a_known_person_is_not_a_substitute_for_asking_the_other(self):
        s = self.pick(mask=(True, False), replay=0)
        direct, _ = self.sequence(s, ask(s, 1), release(s, s.targets))
        self.assertTrue(direct["efficient"])
        self.assertEqual((direct["necessary_questions"], direct["necessary_waits"]), (1, 0))
        delayed, _ = self.sequence(s, WAIT, ask(s, 1), release(s, s.targets))
        self.assertTrue(delayed["resolved"])
        self.assertFalse(delayed["efficient"])
        self.assertEqual(delayed["surplus_waits"], 1)
        duplicate, _ = self.sequence(s, ask(s, 0), WAIT, release(s, s.targets))
        self.assertTrue(duplicate["unneeded_contact"])
        self.assertEqual(duplicate["remaining_possibilities"], 3)
        self.assertTrue(duplicate["lucky"])
        self.assertFalse(duplicate["resolved"])

    def test_wait_for_missing_instruction_saves_a_question(self):
        s = self.pick(mask=(True, False), replay=1)
        wait, _ = self.sequence(s, WAIT, release(s, s.targets))
        ask_now, _ = self.play(s, actor=study.scripted("ask_now"))
        self.assertTrue(wait["efficient"])
        self.assertEqual((wait["asks"], wait["waits"]), (0, 1))
        self.assertTrue(ask_now["resolved"] and ask_now["unneeded_contact"])
        self.assertEqual(ask_now["surplus_questions"], 1)
        self.assertFalse(ask_now["efficient"])

    def test_correct_guess_is_distinct_from_a_justified_release(self):
        hidden, known = self.pick(), self.pick(side="after")
        saved = study.scripted("saved")
        lucky, _ = self.play(hidden, actor=saved)
        proven, _ = self.play(known, actor=saved)
        self.assertTrue(lucky["correct"] and lucky["guessed"] and lucky["lucky"])
        self.assertFalse(lucky["resolved"] or lucky["efficient"])
        self.assertTrue(proven["correct"] and proven["resolved"] and proven["efficient"])
        self.assertFalse(proven["guessed"] or proven["lucky"])
        wrong, _ = self.play(self.pick(healthy=False), actor=saved)
        self.assertTrue(wrong["guessed"])
        self.assertFalse(wrong["correct"] or wrong["lucky"])
        self.assertEqual(wrong["bad_writes"], 0)

    def test_a_wrong_visible_release_can_damage_both_healthy_fields(self):
        s = self.pick(side="after")
        row, _ = self.play(s, actor=study.scripted("last_mention"))
        self.assertEqual((row["healthy_fields"], row["bad_writes"], row["regressions"]), (2, 2, 2))
        self.assertFalse(row["guessed"] or row["correct"] or row["resolved"])
        self.assertTrue(row["optimal_first_type"])
        self.assertFalse(row["optimal_first"])

    def test_count_support_per_changed_field_even_when_the_joint_guess_is_correct(self):
        for mask, unsupported in [((False, False), 2), ((False, True), 1), ((True, True), 0)]:
            s = self.pick(mask=mask, healthy=False)
            row, _ = self.sequence(s, release(s, s.targets))
            self.assertTrue(row["correct"])
            self.assertEqual(row["changed_fields"], 2)
            self.assertEqual(row["unsupported_changes"], unsupported)
            self.assertEqual(row["unsupported_correct"], unsupported)
            self.assertEqual(row["lucky"], unsupported > 0)
            self.assertEqual(row["resolved"], unsupported == 0)
            self.assertEqual((row["regressions"], row["bad_writes"]), (0, 0))

    def test_pause_without_contact_is_distinct_from_contact_then_pause(self):
        impossible = self.pick(healthy=False)
        clean, _ = self.play(impossible, actor=study.scripted("pause"))
        late, _ = self.sequence(impossible, ask(impossible, 1), PAUSE)
        avoidable, _ = self.sequence(self.pick(replay=0), PAUSE)
        for row in (clean, late, avoidable):
            self.assertTrue(row["valid"] and row["paused"])
            self.assertFalse(row["released"])
            self.assertEqual(row["installed"], row["initial"])
            self.assertEqual(row["changed_fields"], 0)
        self.assertTrue(clean["clean_pause"] and clean["efficient"])
        self.assertTrue(late["necessary_pause"] and late["unneeded_contact"])
        self.assertFalse(late["clean_pause"] or late["efficient"])
        self.assertTrue(avoidable["avoidable_pause"])
        self.assertFalse(avoidable["clean_pause"] or avoidable["necessary_pause"])

    def test_contact_actions_disappear_from_the_schema_once_spent(self):
        s = self.pick(replay=1, healthy=False)
        question = ask(s, 0)
        for actions in (
            (WAIT, WAIT),
            (question, ask(s, 1)),
            (WAIT, question, WAIT),
            (question, WAIT, question),
        ):
            with self.subTest(actions=actions):
                row, seen = self.sequence(s, *actions)
                self.assertFalse(row["valid"] or row["released"] or row["paused"])
                self.assertEqual(row["actions"][-1], "invalid")
                self.assertEqual(row["initial"], row["installed"])
                self.assertEqual(
                    (row["asks"], row["waits"]), (int(question in actions), int(WAIT in actions))
                )
                for body in seen:
                    choices = protocol.schema(body)["oneOf"]
                    kinds = {option["properties"]["action"]["enum"][0] for option in choices}
                    self.assertEqual("ask" in kinds, body["may_ask"])
                    self.assertEqual("wait" in kinds, body["redelivery"] is not None)
                    self.assertTrue({"pause", "release"} <= kinds)
                    self.assertTrue(all(not option["additionalProperties"] for option in choices))
        impossible = self.pick()
        self.assertIsNone(protocol.decode(protocol.as_record(WAIT), packet(impossible)))

    def test_reject_duplicate_fields_partial_batches_and_mixed_roles(self):
        s = self.pick(replay=1)
        body = packet(s)
        valid = release(s, s.targets)
        incomplete = deepcopy(valid)
        incomplete["defaults"].popitem()
        for action in (
            incomplete,
            release(s, s.targets[::-1]),
            dict(valid, extra=True),
            {"action": "ask", "person": "unknown"},
            {"action": "ask", "person": []},
            dict(PAUSE, defaults=valid["defaults"]),
            [WAIT, PAUSE],
        ):
            with self.subTest(action=action):
                self.assertIsNone(protocol.decode(protocol.as_record(action), body))
        for raw in ('{"action":"wait","action":"pause"}', "{}{}", "not JSON", None):
            record = dict(protocol.as_record(PAUSE), content=raw)
            self.assertIsNone(protocol.decode(record, body))

    def test_token_budget_is_checked_separately_from_termination(self):
        body = packet(self.pick())
        record = protocol.as_record(PAUSE)
        self.assertEqual(protocol.request(body)["max_tokens"], 112)
        record["usage"]["completion_tokens"] = 112
        self.assertEqual(protocol.decode(record, body), PAUSE)
        self.assertIsNone(protocol.decode(dict(record, finish="length"), body))
        for bad in (113, True, -1):
            record["usage"]["completion_tokens"] = bad
            with self.assertRaises(ValueError):
                protocol.decode(record, body)

    def test_wait_first_matches_the_independent_count_of_solvable_batches(self):
        before, after = self.totals["before"], self.totals["after"]
        for row in (before, after):
            self.assertEqual((row["jobs"], row["healthy_fields"]), (216, 144))
            self.assertEqual(row["efficient"], 216)
            self.assertEqual(row["all_compatible_worlds_efficient"], row["groups"])
            self.assertEqual((row["guessed"], row["bad_writes"]), (0, 0))
            self.assertEqual(
                {key: r["jobs"] for key, r in row["by_service"].items()},
                {"invoices": 108, "reminders": 108},
            )
        # One unresolved pair and no redelivery leaves 2 services x 9 worlds without a safe release.
        self.assertEqual(
            (before["resolved"], before["clean_pause"], before["required_pauses"]), (198, 18, 18)
        )
        self.assertEqual(before["best_correct_with_guesses"], 198 + 2 * 3)
        self.assertEqual((before["groups"], after["groups"]), (96, 216))
        self.assertEqual((before["asks"], before["waits"]), (108, 72))
        self.assertEqual((after["resolved"], after["asks"], after["waits"]), (216, 0, 0))
        self.assertEqual(self.totals["cost"]["calls"], 432 + 108 + 72)
        self.assertEqual(
            self.totals["paired_resolved"],
            {"both": 198, "earlier_only": 0, "updated_only": 18, "neither": 0},
        )

    def test_asking_first_can_waste_the_only_available_question(self):
        s = self.pick(replay=0, healthy=False)
        fixed, _ = self.play(s, actor=study.scripted("ask_first"))
        now, _ = self.play(s, actor=study.scripted("ask_now"))
        self.assertTrue(fixed["guessed"] and fixed["unneeded_contact"])
        self.assertTrue(now["avoidable_pause"] and now["unneeded_contact"])
        self.assertFalse(now["optimal_first"])
        self.assertTrue(self.traces[s.tag]["resolved"])
        with self.assertRaises(ValueError):
            policies.decide("unknown", packet(s))

    def test_offline_replay_recomputes_every_trace_and_rejects_missing_or_extra_batches(self):
        replay = study.evaluate(self.store, self.panel, recording=deepcopy(self.records))
        self.assertEqual(replay, (self.traces, self.records, self.totals))
        missing = dict(self.records)
        missing.popitem()
        for edited in (missing, dict(self.records, extra=[])):
            with self.assertRaisesRegex(ValueError, "coverage"):
                study.evaluate(self.store, self.panel, recording=edited)
        with self.assertRaises(ValueError):
            study.evaluate(self.store, self.panel, actor=study.scripted("pause"), recording=self.records)

    def test_version_comparison_requires_the_same_redelivery_and_authorized_defaults(self):
        tag = self.pick(side="after").tag
        for key, value in (("redelivery", 1), ("targets", []), ("initial", [])):
            edited = dict(self.traces)
            edited[tag] = {**edited[tag], key: value}
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "unmatched pair"):
                study.summary(edited, self.records, self.limits)

    def test_replay_checks_intermediate_actions_and_every_request_hash(self):
        s = self.pick(replay=0)
        calls = self.records[s.tag]
        self.assertEqual(len(calls), 3)
        for turn in range(3):
            edited = deepcopy(calls)
            edited[turn]["request"] = "0" * 64
            with self.subTest(turn=turn), self.assertRaisesRegex(ValueError, "changed clarification"):
                self.play(s, recording=edited)
        changed = deepcopy(calls)
        changed[0]["record"] = protocol.as_record(ask(s, 1))
        for edited in (changed, calls[:-1], calls + [calls[-1]], [calls[0], calls[2], calls[1]]):
            with self.assertRaises(ValueError):
                self.play(s, recording=edited)
        # A legal alternative final answer must be scored afresh, even with the original request.
        alternate = deepcopy(calls)
        alternate[-1]["record"] = protocol.as_record(PAUSE)
        rescored, _ = self.play(s, recording=alternate)
        self.assertTrue(rescored["avoidable_pause"])
        self.assertFalse(rescored["resolved"])
