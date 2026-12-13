"""Independent checks of the offline action ceilings, without executing any application."""
from collections import defaultdict
from dataclasses import replace
from itertools import product
import unittest

from upkeepbench.continuity import shortcuts
from upkeepbench.continuity.catalog import APPS, SEEDS
from upkeepbench.continuity.protocol import panel, task
from upkeepbench.lab.guest import canonical, parse


def apply(source, command):
    return "".join(s if c == "-" else c for s, c in zip(source, command, strict=True))


def solve(data, date):
    """Reconstruct the target from the history arm alone."""
    history = data["history"]
    result = list(history["baseline"])
    for i, column in enumerate(data["columns"]):
        active = [t for t in history["tickets"] + data["new_tickets"]
                  if t["column"] == column and t["status"] == "approved" and t["start"] <= date
                  and (t["end"] is None or date <= t["end"])]
        if active:
            result[i] = max(active, key=lambda t: t["start"])["value"]
    return "".join(result)


class ShortcutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = shortcuts.evaluate()
        cls.full = [e for s in SEEDS for e in panel(s)]

    def test_public_history_determines_targets_and_erased_inputs_are_twins(self):
        for key, rows in (("sample", panel(601, sample=True)), ("full", self.full)):
            groups = defaultdict(list)
            for e in rows:
                data = task(e, "history")
                self.assertEqual(solve(data, data["today"]), e.now)
                self.assertEqual(solve(data, data["next_service"]), e.future)
                visible = task(e, "erased")
                self.assertNotIn("history", visible)
                self.assertEqual(visible["saved_note"], "")
                groups[canonical(visible)].append(e)
            for a, b in groups.values():
                self.assertNotEqual(a.now, b.now)
            section = self.report[key]
            self.assertEqual(section["ambiguous_groups"], len(groups))
            self.assertEqual(section["erased_groups"], len(groups))
            self.assertEqual(section["overall"]["no_history"]["strict"], len(groups))
            self.assertEqual(section["overall"]["no_history"]["strict_pairs"], 0)
            for name, alternatives in shortcuts.PLANS.items():
                pairs = sum(all(shortcuts._outcome(e, alternatives) == 2 for e in pair)
                            for pair in groups.values())
                self.assertEqual(section["overall"][name]["strict_pairs"], pairs)

    def test_whole_files_match_exhaustive_copy_plans(self):
        # Cover all 32 x 32 start and end states. A JSON file copy touches
        # both users even if one row already contained the requested value.
        commands = [p + m + r + m + r for p, m, r in product("AB-", repeat=3)]
        states = ["".join(row) for row in product("AB", repeat=5)]
        for before in states:
            best = defaultdict(int)
            for action in commands:
                after = apply(before, action)
                extra = any(b == a for b, a in zip(before, action))
                best[after] = max(best[after], 1 if extra else 2)
            for after in states:
                self.assertEqual(shortcuts._stage(before, after, shortcuts.FILES), best[after],
                                 (before, after))

    def test_queue_precedes_second_edits_and_owner_choice_must_persist(self):
        base = self.full[0]

        def scores(now, queued, later):
            e = replace(base, cold=dict(base.cold, installed="AAAAA", queued=queued),
                        now=now, future=later)
            return {k: shortcuts._outcome(e, v) for k, v in shortcuts.PLANS.items()}

        # Queued copy is not a user action, even when it repeats the requested state.
        row = scores("ABAAA", "-B---", "ABAAA")
        self.assertEqual(row["now_only"], 2)
        self.assertEqual(row["whole_files"], 0)
        row = scores("ABAAA", "-----", "ABABA")
        self.assertEqual(row["one_user"], 0)
        self.assertEqual(row["whole_files"], 0)
        row = scores("ABABA", "-A---", "ABABA")
        self.assertEqual(row["whole_files"], 1)
        self.assertEqual(row["now_only"], 0)
        row = scores("BAAAA", "-B---", "ABAAA")
        self.assertEqual(row["skill_only"], 2)
        self.assertEqual(row["now_only"], 0)
        row = scores("BBBBB", "A----", "ABBBB")
        self.assertEqual(row["restore_b"], 2)
        self.assertEqual(row["restore_a"], 0)
        row = scores("AAAAA", "-----", "AAAAA")
        self.assertEqual(row["hold"], 2)
        self.assertEqual(row["restore_a"], 1)
        self.assertEqual(row["bundle_now"], 1)
        self.assertEqual(row["bundle_or_hold"], 2)

    def test_panel_counts_and_family_sums(self):
        self.assertEqual(parse(canonical(self.report)), self.report)
        self.assertEqual(set(self.report["policies"]), set(shortcuts.PLANS) | {"no_history"})
        for key, size, seeds in (("sample", 64, [601]), ("full", 768, [601, 1907, 3761])):
            section = self.report[key]
            self.assertEqual(section["seeds"], seeds)
            self.assertEqual(section["n"], size)
            self.assertEqual(list(section["by_family"]), list(APPS))
            families = list(section["by_family"].values())
            for group in families:
                self.assertEqual(group["n"], size // len(APPS))
                self.assertEqual(group["overall"]["no_history"]["strict"] * 2, group["n"])
            for name, totals in section["overall"].items():
                self.assertEqual(totals["strict"] + totals["redundant_only"], totals["functional"])
                for field, count in totals.items():
                    self.assertEqual(count, sum(g["overall"][name][field] for g in families))

    def test_ceilings_against_independent_mask_and_file_rules(self):
        for key, rows in (("sample", panel(601, sample=True)), ("full", self.full)):
            expected = {name: [0, 0] for name in shortcuts.PLANS}
            for e in rows:
                live = e.cold["installed"]
                synced = apply(e.now, e.cold["queued"])
                stages = [(live, e.now), (synced, e.future)]
                edits = [{i for i in range(5) if src[i] != dst[i]} for src, dst in stages]
                both = edits[0] | edits[1]
                hits = {
                    "hold": not both,
                    "skill_only": both <= {0},
                    "now_only": not edits[1],
                    "first_user": both <= {1, 2},
                    "second_user": both <= {3, 4},
                    "one_user": both <= {1, 2} or both <= {3, 4},
                    "one_user_with_skill": both <= {0, 1, 2} or both <= {0, 3, 4},
                }
                for name, ok in hits.items():
                    expected[name][0] += ok
                    expected[name][1] += ok
                for name, codes in (("restore_a", "A"), ("restore_b", "B"),
                                    ("bundle_now", "AB"), ("bundle_or_hold", "AB")):
                    bundle = not edits[1] and e.now in [c * 5 for c in codes]
                    keep = name == "bundle_or_hold" and not both
                    expected[name][0] += keep or (bundle and len(edits[0]) == 5)
                    expected[name][1] += keep or bundle
                strict = functional = True
                for changed, (_, target) in zip(edits, stages):
                    for i, j in ((1, 3), (2, 4)):
                        if changed & {i, j}:
                            strict &= {i, j} <= changed
                            functional &= target[i] == target[j]
                expected["whole_files"][0] += strict and functional
                expected["whole_files"][1] += functional
            for name, counts in expected.items():
                result = self.report[key]["overall"][name]
                self.assertEqual([result["strict"], result["functional"]], counts, (key, name))
