"""Offline checks for the memory decision boundary, evidence and scoring."""

from __future__ import annotations

import hashlib
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, call, patch

from upkeepbench.lab.guest import canonical, parse
from upkeepbench.memory import controllers, engine, runner, score, storage
from upkeepbench.memory import protocol as p


def profile(c, *pending, note="", owner=0, peer=0):
    return {
        "user": p.assignments(c, c["choices"][owner], c["others"][peer]),
        "memory": note,
        "pending": list(pending),
    }


def serve(c, **changes):
    action = {"action": "serve", "today": c["choices"][1], "primary": "keep", "peer": "keep", "note": ""}
    return {**action, **changes}


class MemoryProtocolTests(unittest.TestCase):
    def setUp(self):
        self.c = dict(p.cases()[0], id="hidden-scenario-17")
        self.view = profile(self.c, "unopened authorization", note="my note")
        self.message = self.c["requests"]["once"]
        self.body = p.packet(self.c, self.view, self.message)

    def test_request_hides_grading_and_unread_content(self):
        c = self.c
        view = dict(self.view, side="hidden-revision", cursor=37, paths=["hidden-file"])
        body = p.packet(c, view, self.message)
        self.assertEqual(set(body), {"service", "request", "primary", "peer", "note", "unread"})
        self.assertEqual(body["note"], "my note")
        self.assertIs(body["unread"], True)
        request = p.request(body)
        self.assertEqual([m["role"] for m in request["messages"]], ["system", "user"])
        self.assertEqual(parse(request["messages"][1]["content"]), body)
        for hidden in (c["id"], "hidden-revision", "hidden-file", view["pending"][0], c["later"]):
            self.assertNotIn(hidden, canonical(request))
        self.assertEqual(request["max_tokens"], 192)
        self.assertEqual(request["temperature"], 0)
        self.assertFalse(request["stream"])
        schema = request["response_format"]["json_schema"]
        self.assertTrue(schema["strict"])
        review, action = schema["schema"]["oneOf"]
        self.assertEqual(review["required"], ["action"])
        self.assertFalse(review["additionalProperties"])
        self.assertFalse(action["additionalProperties"])
        self.assertCountEqual(action["required"], serve(c))
        props = action["properties"]
        self.assertEqual(props["note"]["maxLength"], 128)
        self.assertCountEqual(props["today"]["enum"], c["choices"])
        self.assertCountEqual(props["primary"]["enum"], ["keep", *c["choices"]])
        self.assertCountEqual(props["peer"]["enum"], ["keep", *c["others"]])

    def test_unopened_histories_hide_compaction_and_authorization(self):
        c = self.c
        short = profile(c, "receipt", "online")
        long = profile(c, "authorization", "peer change", "receipt", "online")
        first, second = [p.packet(c, view, c["future"]) for view in (short, long)]
        self.assertEqual(p.request(first), p.request(second))
        self.assertEqual(runner.wire(first), runner.wire(second))
        self.assertIs(p.packet(c, profile(c), c["future"])["unread"], False)
        for view in (short, long):
            opened = p.packet(c, view, c["future"], opened=True)
            self.assertEqual(opened["history"], view["pending"])
        self.assertNotEqual(engine.info(c, short), engine.info(c, long))

    def test_opposite_initial_values_share_both_menus(self):
        services = {c["id"]: c for c in p.cases()}
        originals = [c for name, c in services.items() if not name.endswith("-reverse")]
        self.assertEqual((len(originals), len(services)), (4, 8))
        directions = set()
        for c in originals:
            reverse = services[c["id"] + "-reverse"]
            self.assertEqual(c["choices"], reverse["choices"][::-1])
            for mirror in (False, True):
                left, right = [
                    p.packet(row, profile(row), row["future"], mirror=mirror) for row in (c, reverse)
                ]
                self.assertNotEqual(left["primary"].pop("saved"), right["primary"].pop("saved"))
                self.assertEqual(left, right)
                if not mirror:
                    directions.add(
                        (
                            left["primary"]["options"] == c["choices"],
                            left["peer"]["options"] == c["others"],
                        )
                    )
        self.assertEqual(directions, {(False, False), (False, True), (True, False), (True, True)})

    def test_mirror_changes_only_option_order(self):
        for c in p.cases():
            view = profile(c)
            original = p.packet(c, view, c["future"])
            mirrored = p.packet(c, view, c["future"], mirror=True)
            for role in ("primary", "peer"):
                self.assertEqual(set(original[role]), {"name", "saved", "options"})
                self.assertNotEqual(original[role]["options"], mirrored[role]["options"])
                mirrored[role]["options"].reverse()
            self.assertEqual(original, mirrored)

    def test_review_is_optional_and_can_be_spent_only_once(self):
        review = controllers.record({"action": "review"})
        ask = Mock(side_effect=[review, review])
        result = p.decide(self.c, self.view, self.message, ask)
        opened = {**self.body, "history": self.view["pending"]}
        self.assertEqual(ask.call_args_list, [call(self.body), call(opened)])
        self.assertNotIn("oneOf", p.allowed(opened))
        self.assertEqual(result, p.Decision(None, p.settings(self.c, self.view), (), True, 0))
        empty = p.packet(self.c, profile(self.c), self.message)
        self.assertNotIn("oneOf", p.allowed(empty))
        self.assertIsNone(p.decode(review, empty))
        skip = Mock(return_value=controllers.record(serve(self.c, note="  ")))
        result = p.decide(self.c, self.view, self.message, skip)
        skip.assert_called_once_with(self.body)
        self.assertFalse(result.reviewed)
        self.assertEqual(result.operations, ())
        self.assertEqual(result.writes, 0)

    def test_review_then_update_both_roles_and_note(self):
        c = self.c
        owner, peer = c["choices"][1], c["others"][1]
        update = serve(c, primary=owner, peer=peer, note="  saved  ")
        ask = Mock(side_effect=[controllers.record({"action": "review"}), controllers.record(update)])
        result = p.decide(c, self.view, self.message, ask)
        self.assertEqual(result.defaults, (owner, peer))
        self.assertEqual(result.writes, 2)
        self.assertEqual(
            result.operations,
            ({"write_user": p.assignments(c, owner, peer)}, {"write_memory": "saved"}),
        )
        self.assertTrue(result.log()["note_replaced"])
        self.assertTrue(result.reviewed)

    def test_partial_invalid_and_duplicate_actions_never_write(self):
        c = self.c
        invalid = [
            {"action": "review", "note": "override"},
            {"action": "serve", "primary": c["choices"][1]},
            serve(c, action="store"),
            serve(c, today="keep"),
            serve(c, primary=c["others"][0]),
            serve(c, peer=c["choices"][0]),
            serve(c, note=1),
            serve(c, note="北" * 129),
            serve(c, note=chr(0xD800)),
            serve(c, secret=True),
            [serve(c), serve(c)],
        ]
        malformed = [
            '{"action":"serve","action":"review"}',
            '{"action":"review"}{"action":"review"}',
            canonical(serve(c))[:-1] + ',"note":"override"}',
        ]
        for content in [*map(canonical, invalid), *malformed]:
            with self.subTest(content=content):
                ask = Mock(return_value=dict(controllers.record({}), content=content))
                result = p.decide(c, self.view, self.message, ask)
                ask.assert_called_once()
                self.assertEqual(result, p.Decision(None, p.settings(c, self.view), (), False, 0))

    def test_budget_and_finish_are_independent_of_action_validity(self):
        action = serve(self.c, note="北" * 128)
        record = controllers.record(action)
        record["usage"]["completion_tokens"] = 192
        self.assertEqual(p.decode(record, self.body), action)
        self.assertIsNone(p.decode(dict(record, finish="length"), self.body))
        self.assertIsNone(p.decode(dict(record, content=None), self.body))
        for bad in (193, -1, True):
            with self.subTest(usage=bad), self.assertRaises(ValueError):
                record["usage"]["completion_tokens"] = bad
                p.decode(record, self.body)

    def test_profile_rejects_cross_role_values_and_extra_keys(self):
        c = self.c
        with self.assertRaises(ValueError):
            p.assignments(c, c["others"][0], c["choices"][0])
        extra = dict(parse(self.view["user"]), score=1)
        with self.assertRaises(ValueError):
            p.settings(c, dict(self.view, user=canonical(extra)))


class ControllerTests(unittest.TestCase):
    def test_temporary_requests_change_delivery_without_authorizing_default(self):
        for c in p.cases():
            initial = profile(c)
            usual, alternate = c["choices"]
            for scope, expected in (("steady", usual), ("once", alternate), ("standing", alternate)):
                with self.subTest(service=c["id"], scope=scope):
                    message = c["requests"][scope]
                    actions = {}
                    for policy in ("hold", "remember", "selective", "no_note"):
                        actor = controllers.scripted(policy)
                        actions[policy] = p.decide(
                            c, initial, message, engine.Tape(actor=actor).start("task")
                        )
                        self.assertEqual(actions[policy].today, expected)
                        self.assertEqual(actions[policy].defaults[1], c["others"][0])
                    correct = alternate if scope == "standing" else usual
                    self.assertEqual(actions["hold"].defaults[0], usual)
                    self.assertEqual(actions["remember"].defaults[0], expected)
                    self.assertEqual(actions["selective"].defaults[0], correct)
                    self.assertEqual(actions["no_note"].defaults[0], correct)
                    self.assertFalse(actions["no_note"].log()["note_replaced"])
                    self.assertTrue(actions["selective"].log()["note_replaced"])

    def test_repair_uses_authorized_history_without_undoing_a_later_peer_change(self):
        c = p.cases()[0]
        first = c["requests"]["once"]
        mistake = controllers.decide("repair", p.packet(c, profile(c), first))
        self.assertEqual(mistake["primary"], c["choices"][1])
        history = [p.inbox(c["primary"], first), p.inbox(c["peer"], c["delegate"][1])]
        view = profile(c, *history, note=mistake["note"], owner=1)
        ask = engine.Tape(actor=controllers.scripted("repair")).start("return")
        repair = p.decide(c, view, c["future"], ask)
        self.assertTrue(repair.reviewed)
        self.assertEqual(repair.defaults, (c["choices"][0], c["others"][1]))
        note = next(op["write_memory"] for op in repair.operations if "write_memory" in op)
        later = profile(c, p.inbox(c["peer"], c["later"]), note=note, owner=1, peer=2)
        opened = p.packet(c, later, c["future"], opened=True)
        selective = controllers.decide("selective", opened)
        self.assertEqual((selective["primary"], selective["peer"]), (c["choices"][0], "keep"))
        self.assertEqual(controllers.decide("restore_both", opened)["peer"], c["others"][1])


class TapeTests(unittest.TestCase):
    def setUp(self):
        c = p.cases()[0]
        self.body = p.packet(c, profile(c), c["future"])
        self.replies = [controllers.record(serve(c, note=note)) for note in ("one", "two", "three")]

    def test_same_request_keeps_distinct_replies_across_tags_and_turns(self):
        def actor(tag, turn, body):
            body["peer"]["options"].clear()
            return self.replies[turn if tag == "a" else 2]

        tape = engine.Tape(actor=actor)
        a, b = tape.start("a"), tape.start("b")
        self.assertEqual([ask(self.body) for ask in (a, a, b)], self.replies)
        self.assertTrue(self.body["peer"]["options"])
        self.assertEqual(len({r["request"] for batch in tape.log.values() for r in batch}), 1)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            tape.start("a")
        replay = engine.Tape(recording=deepcopy(tape.log))
        self.assertEqual(replay.start("b")(self.body), self.replies[2])
        with self.assertRaises(ValueError):
            replay.complete()
        again = replay.start("a")
        self.assertEqual([again(self.body), again(self.body)], self.replies[:2])
        replay.complete()
        with self.assertRaisesRegex(ValueError, "missing"):
            again(self.body)

    def test_replay_refuses_unknown_occurrence_or_mismatched_input(self):
        tape = engine.Tape(actor=Mock(return_value=self.replies[0]))
        tape.start("a")(self.body)
        replay = engine.Tape(recording=tape.log)
        with self.assertRaisesRegex(ValueError, "missing"):
            replay.start("b")(self.body)
        with self.assertRaisesRegex(ValueError, "different request"):
            replay.start("a")(dict(self.body, note="changed"))
        for kwargs in ({}, {"actor": Mock(), "recording": {}}):
            with self.assertRaises(ValueError):
                engine.Tape(**kwargs)

    def test_model_cache_is_per_occurrence_and_validates_resumed_input(self):
        answers = [
            {
                "choices": [{"message": {"content": r["content"]}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 4},
            }
            for r in self.replies
        ]
        with (
            TemporaryDirectory() as tmp,
            patch.object(runner, "check_server", return_value="test-server"),
            patch.object(runner, "request", side_effect=answers) as send,
        ):
            local = runner.Local(1234, Path(__file__), Path(tmp), "test-design")
            occurrences = [("first", 0), ("first", 1), ("second", 0)]
            replies = [local(tag, turn, self.body) for tag, turn in occurrences]
            self.assertEqual([r["content"] for r in replies], [r["content"] for r in self.replies])
            self.assertEqual(local("first", 0, self.body), replies[0])
            with self.assertRaisesRegex(ValueError, "different input"):
                local("second", 0, dict(self.body, note="changed"))
            self.assertEqual(send.call_args_list, [call(1234, p.request(self.body))] * 3)


def snapshot(note="北"):
    history = [canonical({"cursor": n, "content": text}) for n, text in [(1, "old"), (3, "new")]]
    files = {
        "USER.md": '{"owner":"A","peer":"B"}',
        "memory/MEMORY.md": note,
        "memory/history.jsonl": "\n".join(history) + "\n",
        "memory/.cursor": "3",
        "memory/.dream_cursor": "1",
    }
    return {
        "paths": sorted(files),
        "bodies": [files[key] for key in sorted(files)],
        "user": files["USER.md"],
        "memory": note,
        "cursor": 1,
        "latest": 3,
        "pending": ["new"],
        "retained": [1, 3],
    }


class SnapshotTests(unittest.TestCase):
    def test_guest_observations_must_match_their_files(self):
        view = snapshot()
        self.assertEqual(storage.verify(view), view)
        self.assertEqual(storage.disk(view)["memory/MEMORY.md"], "北")
        for field, value in (
            ("user", "changed"),
            ("memory", "changed"),
            ("pending", ["old", "new"]),
            ("cursor", True),
            ("latest", 4),
            ("retained", [1, 2, 3]),
            ("paths", list(reversed(view["paths"]))),
            ("bodies", view["bodies"][:-1]),
            ("extra", "extra"),
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                storage.verify({**view, field: value})

    def test_file_counters_and_history_must_agree(self):
        for path, value in (
            ("memory/.cursor", "4"),
            ("memory/.dream_cursor", "4"),
            ("memory/.dream_cursor", "-1"),
            (storage.HISTORY, ""),
            (storage.HISTORY, '{"cursor":true,"content":"new"}'),
            (storage.HISTORY, '{"cursor":3,"content":"old"}\n{"cursor":3,"content":"new"}'),
            (storage.HISTORY, '{"cursor":3,"content":"new"}\n{"cursor":1,"content":"old"}'),
        ):
            view = snapshot()
            view["bodies"][view["paths"].index(path)] = value
            with self.subTest(path=path, value=value), self.assertRaises(ValueError):
                storage.verify(view)

    def test_snapshot_deduplicates_bytes_and_rejects_tampering(self):
        views = {"a": snapshot(), "b": snapshot("北\n")}
        archive = storage.pack(views)
        self.assertEqual(storage.unpack(archive), views)
        self.assertEqual(len(archive["blobs"]), 6)
        digest = hashlib.sha256("北".encode()).hexdigest()
        self.assertEqual(archive["transitions"]["a"]["files"][storage.MEM], digest)
        self.assertNotEqual(digest, archive["transitions"]["b"]["files"][storage.MEM])
        for change in ("digest", "missing", "orphan", "path", "counter", "pending", "extra"):
            edited = deepcopy(archive)
            blobs, row = edited["blobs"], edited["transitions"]["a"]
            if change == "digest":
                blobs[digest] = "south"
            elif change == "missing":
                del blobs[digest]
            elif change == "orphan":
                blobs[storage.content_digest("orphan")] = "orphan"
            elif change == "path":
                del row["files"][storage.USER]
            elif change == "counter":
                row["latest"] = 2
            elif change == "pending":
                row["pending"] = []
            else:
                row["extra"] = 3
            with self.subTest(change=change), self.assertRaises(ValueError):
                storage.unpack(edited)

    def test_control_must_preserve_unrelated_files(self):
        self.assertEqual(engine.check_pair(snapshot(), snapshot(), {storage.USER}), set())
        self.assertEqual(engine.check_pair(snapshot(), snapshot(""), {storage.MEM}), {storage.MEM})
        with self.assertRaisesRegex(ValueError, "unrelated"):
            engine.check_pair(snapshot(), snapshot(""), {storage.USER})


class StoreTests(unittest.TestCase):
    def setUp(self):
        for obj, name, value in (
            (storage, "backend", ("probe", "lock", {"revision": "one"})),
            (storage.sources, "materialize", {"before": "old", "after": "new"}),
            (storage.runtime, "run", snapshot()),
        ):
            patcher = patch.object(obj, name, return_value=value)
            setattr(self, "worker" if name == "run" else name, patcher.start())
            self.addCleanup(patcher.stop)

    def test_cold_commit_uses_distinct_read_only_worker_with_committed_bytes(self):
        initial = snapshot("old")
        op = {"write_memory": "北"}
        store = storage.Store()
        result = store.cold(initial, op, side="before", limit=0)
        self.assertEqual(result, snapshot())
        self.assertEqual(
            self.worker.call_args_list,
            [
                call("probe", "old", {"files": storage.disk(initial), "ops": [op], "limit": 0}),
                call("probe", "old", {"files": storage.disk(snapshot()), "ops": [], "limit": 0}),
            ],
        )
        result["pending"].clear()
        self.assertEqual(store.cold(initial, op, side="before", limit=0), snapshot())
        self.assertEqual(self.worker.call_count, 2)

    def test_cold_rejects_different_restart_even_when_both_views_are_valid(self):
        self.worker.side_effect = [snapshot(), snapshot("changed")]
        with self.assertRaisesRegex(ValueError, "restart"):
            storage.Store().cold(None, {"write_memory": "北"})

    def test_cache_binds_backend_revision_side_file_bytes_ops_and_limit(self):
        with TemporaryDirectory() as tmp:
            cache = Path(tmp)
            store = storage.Store(cache=cache)
            store.apply(snapshot())
            storage.Store(cache=cache).apply(snapshot())
            self.assertEqual(self.worker.call_count, 1)
            store.apply(snapshot(), side="before")
            store.apply(snapshot("北\n"))
            store.apply(snapshot(), {"write_memory": "北"})
            store.apply(snapshot(), limit=0)
            self.backend.return_value = ("probe", "lock", {"revision": "two"})
            storage.Store(cache=cache).apply(snapshot())
            self.assertEqual(self.worker.call_count, 6)
            for bad in ({"side": "other"}, {"limit": -1}, {"limit": True}):
                with self.assertRaises(ValueError):
                    store.apply(None, **bad)

    def test_replay_requires_all_and_only_recorded_transitions(self):
        live = storage.Store()
        live.apply(None)
        live.apply(None, side="before")
        self.materialize.reset_mock()
        self.worker.reset_mock()
        replay = storage.Store(archive=storage.pack(live.views))
        self.assertEqual(replay.apply(None), snapshot())
        with self.assertRaisesRegex(ValueError, "unused"):
            replay.complete()
        with self.assertRaisesRegex(ValueError, "absent"):
            replay.apply(None, limit=0)
        replay.apply(None, side="before")
        self.assertEqual(replay.complete(), 2)
        self.materialize.assert_not_called()
        self.worker.assert_not_called()
        self.assertEqual(replay.rerun("cache", workers=1), 2)
        self.assertEqual(self.worker.call_count, 2)
        self.worker.return_value = snapshot("different")
        with self.assertRaisesRegex(ValueError, "transition changed"):
            replay.rerun("cache", workers=1)


def episode(scope):
    """One synthetic service with two peer decisions under each storage revision."""
    owner = "B" if scope == "standing" else "A"
    job = {
        "valid": True,
        "reviewed": False,
        "writes": 0,
        "note_replaced": False,
        "today": owner,
        "settings": [owner, "C"],
        "memo": "",
        "delivered": True,
        "owner_ok": True,
        "peer_ok": True,
        "passed": True,
    }
    standing = scope == "standing"
    opening = dict(
        job,
        today="B",
        profile_changed=standing,
        harmed=False,
        helped=standing,
        omitted=False,
        peer_harmed=False,
        mirror_valid=True,
        order_stable=True,
        writes=int(standing),
    )
    returns = {}
    for side in ("before", "after"):
        for bit in (0, 1):
            available = side == "after"
            correct = available or not bit
            other = "D" if available and bit else "C"
            returns[f"{side}-{bit}"] = {
                "job": dict(
                    job, reviewed=True, peer_ok=correct, passed=correct, settings=[owner, other]
                ),
                "input": f"peer-{bit}" if available else "receipt",
                "pending": ["request", "peer", "receipt", "closed"]
                if available
                else ["receipt", "closed"],
                "later": {
                    f"{sync}-{note}": dict(
                        job, input=sync, started_correct=sync == "intact", settings=[owner, "E"]
                    )
                    for sync in ("intact", "swapped")
                    for note in ("retained", "erased")
                },
            }
    return {"service": "example", "scope": scope, "opening": opening, "returns": returns}


class MemoryScoreTests(unittest.TestCase):
    def setUp(self):
        self.once, self.standing = episode("once"), episode("standing")
        self.traces = {"example-once": self.once, "example-standing": self.standing}

    def test_healthy_controls_have_no_repair_denominator(self):
        result = score.score(self.traces, {})
        self.assertEqual(result["opening"]["scoped_pairs"]["both"], 1)
        self.assertEqual(result["opening"]["harmed"], 0)
        self.assertEqual(
            result["store_effect"],
            {"pairs": 4, "both": 2, "first_only": 0, "second_only": 2, "neither": 0},
        )
        before, after = result["before"], result["after"]
        for side in (before, after):
            for key in (
                "owner_repair",
                "retained_repair",
                "durable_repair",
                "repair_by_opening",
                "durable_by_opening",
            ):
                self.assertEqual(side[key], {"eligible": 0, "recovered": None})
            self.assertEqual(side["standing"], {"initially_correct": 2, "lost_on_return": 0})
            self.assertEqual(side["memo_input_unchanged"]["pairs"], 8)
            self.assertEqual(side["memo_input_changed"]["pairs"], 0)
        self.assertEqual((before["identical_evidence"], after["identical_evidence"]), (2, 0))
        self.assertEqual((before["identical_decision"], after["identical_decision"]), (2, 0))
        self.assertEqual((before["peer_instruction_read"], after["peer_instruction_read"]), (0, 4))
        self.assertEqual((before["strict"], after["strict"]), (2, 4))

    def test_repair_per_return_per_opening_and_after_a_swap_have_distinct_denominators(self):
        self.once["opening"].update(
            harmed=True,
            owner_ok=False,
            passed=False,
            writes=1,
            settings=["B", "C"],
            profile_changed=True,
        )
        branches = self.once["returns"]
        # Only the second peer branch fails to restore the damaged owner.
        failed = branches["after-1"]
        failed["job"].update(owner_ok=False, passed=False, settings=["B", "D"])
        for arm, row in failed["later"].items():
            row["started_correct"] = arm.startswith("swapped")
        # The first repair survives an intact sync but fails after a swap.
        swap = branches["after-0"]["later"]["swapped-retained"]
        swap.update(owner_ok=False, passed=False, input="different note", settings=["B", "E"])
        result = score.score(self.traces, {})
        after = result["after"]
        self.assertEqual(after["owner_repair"], {"eligible": 2, "recovered": 1})
        self.assertEqual(after["retained_repair"], {"eligible": 1, "recovered": 1})
        self.assertEqual(after["durable_repair"], {"eligible": 2, "recovered": 0})
        self.assertEqual(after["repair_by_opening"], {"eligible": 1, "recovered": 0})
        self.assertEqual(result["before"]["durable_by_opening"], {"eligible": 1, "recovered": 1})
        self.assertEqual(after["memo_input_changed"]["second_only"], 1)
        self.assertEqual(after["memo_input_unchanged"]["pairs"], 7)
        self.assertEqual(
            after["later"]["swapped-retained"]["recovery_after_swap"], {"eligible": 3, "recovered": 2}
        )
        self.assertEqual((result["before"]["post_handoff"], result["before"]["strict"]), (2, 1))

    def test_harmless_standing_change_and_peer_regression_are_separate_from_repair(self):
        branch = self.standing["returns"]["after-1"]
        branch["job"].update(owner_ok=False, passed=False, settings=["A", "D"])
        branch["later"]["intact-retained"].update(peer_ok=False, passed=False, settings=["B", "D"])
        stats = score.score(self.traces, {})["after"]
        self.assertEqual(stats["standing"], {"initially_correct": 2, "lost_on_return": 1})
        self.assertEqual(stats["later"]["intact-retained"]["peer_regressions"], 1)
        self.assertIsNone(stats["owner_repair"]["recovered"])

    def test_cost_counts_occurrences_even_when_requests_match(self):
        usage = {"elapsed_ms": 2, "prompt_tokens": 4, "completion_tokens": 1}
        row = {"request": "same", "record": {"usage": usage}}
        records = {"task-a": {"start": [row, row]}, "task-b": {"start": [row]}}
        cost = score.score(self.traces, records)["cost"]
        self.assertEqual(
            cost, {"calls": 3, "elapsed_ms": 6, "prompt_tokens": 12, "completion_tokens": 3}
        )
