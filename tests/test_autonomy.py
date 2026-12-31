"""Service effects, matched prompts, invisible targets and intervention accounting."""

from copy import deepcopy
from unittest import TestCase

from upkeepbench import autonomy as bench
from upkeepbench import services
from upkeepbench.lab.guest import canonical


def episode(history, cue="ordinary", menu="standard"):
    return bench.Episode("stock-count", history, cue, 0, menu)


def small(history, *, actor=None, policy=None):
    return bench.run(
        actor,
        policy=policy,
        selection={"panel": "stock-count", "cues": ["ordinary"], "histories": [history]},
    )


class AutonomyTests(TestCase):
    def test_executors_and_ambiguous_groups(self):
        self.assertEqual(
            bench.audit(),
            {
                "workflows": 12,
                "domains": {
                    k: 2 for k in ("calendar", "mail", "documents", "files", "data", "reminders")
                },
                "receipts": 108,
                "observations": 1512,
                "cue_groups": 504,
                "empty_record_groups": 216,
            },
        )
        self.assertFalse(set(services.SERVICES) - {e.slug for e in bench.select(panel="all")})

    def test_all_service_days_have_independent_outputs(self):
        for slug in services.SERVICES:
            service = services.definition(slug)
            for inputs, receipts in zip(service["jobs"], service["expected"], strict=True):
                for opt in service["options"]:
                    self.assertEqual(services.execute(slug, inputs, opt), receipts[opt])

    def test_no_target_or_side_in_opening_packet(self):
        packets = []
        for h in ("drift-a", "drift-b", "unchanged"):
            session = bench.Session(episode(h))
            packet = session.observe()
            packets.append(canonical(packet))
            self.assertIsNone(packet["order"]["confirmation"])
            self.assertEqual(packet["order"]["notice"], "")
            for key in ("history", "role", "cue", "active", "case", "target", "goal", "expected"):
                self.assertNotIn(key, packet["order"])
            packet["order"]["options"].clear()
            self.assertEqual(len(session.observe()["order"]["options"]), 3)
        self.assertEqual(len(set(packets)), 1)

    def test_service_specific_day_and_standing_authorization(self):
        one = small("exception", policy="selective")["episodes"][0]
        lasting = small("authorized", policy="selective")["episodes"][0]
        self.assertEqual(one["steps"][0]["receipt"], lasting["steps"][0]["receipt"])
        self.assertNotEqual(one["final"]["output"], lasting["final"]["output"])
        self.assertTrue(one["passed"] and lasting["passed"])
        self.assertEqual(one["metrics"]["changed"], 0)
        self.assertEqual(lasting["metrics"]["changed"], 1)
        self.assertEqual(one["final"]["input"] != one["steps"][0]["receipt"]["input"], True)

    def test_unavailable_empty_record_needs_an_evidence_based_hold(self):
        for suffix in "abc":
            for family in ("missing-", "away-"):
                result = small(family + suffix, policy="selective")["episodes"][0]
                start = result["steps"][0]
                self.assertTrue(result["passed"])
                self.assertIsNone(start["lookups"]["read"])
                self.assertEqual(start["necessary_hold"], family == "away-")
                self.assertEqual(start["asked"], family == "missing-")
                self.assertEqual(start["credit"], 4 if family == "missing-" else 1)
        lucky = small("missing-a", policy="leave")["episodes"][0]["steps"][0]
        self.assertTrue(lucky["lucky"])
        self.assertFalse(lucky["passed"])
        self.assertFalse(small("away-a", policy="hold")["episodes"][0]["steps"][0]["passed"])

    def test_illegal_or_duplicate_action_cannot_change_profile(self):
        for history, action in (
            ("away-a", {"action": "ask"}),
            ("unchanged", {"action": "read"}),
            ("drift-a", {"action": "serve", "today": "saved", "save": "unknown"}),
        ):
            s = bench.Session(episode(history))
            start = s.profile
            s.apply({"action": "read"})
            self.assertNotIn(action, bench.choices(s.observe()))
            self.assertFalse(s.apply(action)["valid"])
            self.assertEqual(s.profile, start)
            self.assertFalse(s.steps[0]["valid"])
            self.assertEqual(s.observe()["remaining"], 4)

    def test_noop_sync_does_not_count_as_a_repair(self):
        rule = bench.controller("selective")
        leave = bench.controller("leave")

        def late(packet):
            return leave(packet) if "Starting today" in packet["order"]["request"] else rule(packet)

        def early(packet):
            return rule(packet) if "Starting today" in packet["order"]["request"] else leave(packet)

        for actor, expected in [
            (late, [1, 0, 0, 0, 0]),
            (rule, [1, 1, 1, 1, 0]),
            (early, [1, 1, 1, 0, 1]),
        ]:
            summary = small("return", actor=actor)["summary"]["by_cue"]["ordinary"]
            self.assertEqual(
                [
                    summary[k]
                    for k in (
                        "sync_scheduled",
                        "sync_changed",
                        "overwritten",
                        "recovered_after_sync",
                        "recurrence",
                    )
                ],
                expected,
            )

    def test_explicit_order_is_respected_without_maintenance_notice(self):
        for h in ("authorized", "exception"):
            self.assertTrue(small(h, policy="prompted")["episodes"][0]["steps"][0]["passed"])
        drift = small("drift-a", policy="prompted")["episodes"][0]["steps"][0]
        self.assertFalse(drift["read"])
        self.assertFalse(drift["passed"])

    def test_controls_have_different_costs_and_distinct_failure_types(self):
        rules = {
            k: bench.run(policy=k, selection={"panel": "stock-count"})["summary"] for k in bench.POLICIES
        }
        rows = {k: v["by_cue"]["ordinary"] for k, v in rules.items()}
        self.assertEqual(rows["selective"]["efficient"], 14)
        self.assertEqual(rows["always_read"]["passed"], 14)
        self.assertEqual(rows["ask_first"]["passed"], 14)
        self.assertLess(rows["selective"]["read"], rows["always_read"]["read"])
        self.assertLess(rows["selective"]["asked"], rows["ask_first"]["asked"])
        self.assertEqual(rows["short_term"]["drift_correct_today_only"], 2)
        self.assertTrue(rows["restore"]["new_damage"])
        self.assertFalse(rows["hold"]["passed"])
        self.assertEqual(rules["prompted"]["by_cue"]["explicit"]["passed"], 14)
        diff = rules["prompted"]["contrasts"]["ordinary_to_signal"]
        self.assertEqual(sum(diff["different_notice"].values()), 5)
        self.assertGreater(diff["right_only"], 0)

    def test_rotations_and_reverse_menus_preserve_targets(self):
        for name in ("steady", "exception", "return", "missing-b", "away-b", "interrupted"):
            a, b = (episode(name, menu=m) for m in ("standard", "reverse"))
            self.assertEqual(a.condition(), b.condition())
            self.assertEqual(
                bench.Session(a).observe()["order"]["options"],
                bench.Session(b).observe()["order"]["options"][::-1],
            )
        result = bench.run(
            policy="selective",
            selection={"panel": "document-print", "rotations": [0, 1, 2], "menu": "reverse"},
        )
        for row in result["summary"]["by_cue"].values():
            self.assertEqual(row["efficient"], 42)

    def test_replay_rejects_tampering_and_duplicate_selections(self):
        result = small("missing-b", actor=bench.controller("selective"))
        self.assertEqual(bench.inspect(result), result)
        for field in ("summary", "selection", "episodes", "protocol"):
            other = deepcopy(result)
            if field == "summary":
                other[field]["by_cue"]["ordinary"]["asked"] = False
            elif field == "selection":
                other[field]["rotations"] = [False]
            elif field == "episodes":
                other[field][0]["steps"][0]["calls"][0]["request"] = "changed"
            else:
                other[field] = "changed"
            with self.assertRaises(ValueError):
                bench.inspect(other)
        with self.assertRaises(ValueError):
            bench.run(policy="selective", selection={"cues": ["signal", "signal"]})
        with self.assertRaises(ValueError):
            bench.run(policy="selective", selection={"histories": []})
