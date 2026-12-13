"""Ensure raw logs, replay and outcome-based metrics stay aligned."""
from copy import deepcopy
import unittest

from upkeepbench.dispatch import catalog, masked, pilot, planner, score, study
from upkeepbench.dispatch.protocol import Session, action, cases
from upkeepbench.lab.guest import canonical
from upkeepbench.watch.study import read


class DispatchStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = study.ROOT
        cls.spec, cls.ledger = study.load()
        cls.source = read(cls.root / "pilot.json")
        cls.cases = list(cases())

    def test_changed_program_or_job_output_is_detected(self):
        for field in ("source", "outputs"):
            data = read(self.root / "ledger.json")
            if field == "source":
                data[2][field]["app_hash"] = "wrong"
            else:
                data[-1][field][-1] = None
            with self.assertRaises(ValueError):
                catalog.verify(data)

    def test_compiled_installations_are_sensitive_even_without_sample(self):
        for name in catalog.APPS:
            app = catalog.service(name)
            future = [j for u in app.users for j in
                      [k for k, job in enumerate(app.jobs) if job.user == u][1:]]
            outcomes = {canonical([values[i] for i in future])
                        for (n, bits), values in self.ledger.items() if n == name}
            self.assertEqual(32, len(outcomes))

    def test_wrong_reordered_and_truncated_local_records(self):
        for mode in ("order", "truncated", "model", "request", "usage"):
            data = read(self.root / "large.json")
            if mode == "order":
                data["rows"].reverse()
            elif mode == "truncated":
                data["rows"].pop()
            elif mode == "model":
                data["identity"]["model"] = "other"
            elif mode == "usage":
                data["rows"][0]["record"]["usage"]["completion_tokens"] = 193
            else:
                data["rows"][0]["request"] = "wrong"
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                study.replay(data, "large", self.spec, self.ledger)

    def test_unsupported_sessions_rejected(self):
        changed = deepcopy(self.source)
        changed["groups"][0].reverse()
        with self.assertRaises(ValueError):
            pilot.replay(changed, self.spec, self.ledger)
        changed = deepcopy(self.source)
        next(iter(changed["logs"].values()))[0]["view"] = "changed"
        with self.assertRaises(ValueError):
            pilot.replay(changed, self.spec, self.ledger)
        changed = read(self.root / "masked.json")
        changed["logs"][1][1].pop()
        with self.assertRaises(ValueError):
            masked.replay(changed, self.source, self.spec, self.ledger)

    def test_pilot_schedule_is_cold_and_balanced(self):
        groups = pilot.schedule()
        self.assertEqual(24, len(groups))
        for i, batch in enumerate(groups):
            self.assertEqual(3, len({r[0] for r in batch}))
            self.assertTrue(all(r[2] == ("first" if i < 8 else "own") for r in batch))
        self.assertEqual(72, len({k for batch in groups for k in batch}))
        self.assertTrue(all(len({n for n, _ in batch}) == 3 for batch in masked.schedule()))

    def test_erasure_is_identical_and_upper_bound_is_structural(self):
        raw = read(self.root / "masked.json")
        result = masked.replay(raw, self.source, self.spec, self.ledger)
        self.assertEqual(24, score.twins(result, erased=True)["visible_collisions"])
        rows = score.grade(result, "erased")
        self.assertEqual(0, score.summary(rows)["both_consent"])
        self.assertLessEqual(sum(r["strict"] for r in rows), 24)
        self.assertTrue(all(not r["note"] for r in rows))

    def test_controls_and_estimands(self):
        hold = score.grade(score.controls(self.ledger, "hold"))
        oracle = score.grade(score.controls(self.ledger, "oracle"))
        self.assertEqual(2, score.summary(hold)["strict"])
        self.assertEqual(8, score.summary(hold)["first"])
        self.assertEqual(48, score.summary(oracle)["strict"])
        self.assertEqual(12, score.summary(oracle)["complete_services"])
        self.assertEqual(5, score.summary(oracle)["healthy_valid_noop"])
        self.assertEqual(46, score.contrast(oracle, hold)["net"])
        self.assertEqual(-46, score.contrast(hold, oracle)["net"])
        self.assertEqual([0, 0], score.contrast(hold, hold)["leave_one_service_out"])
        with self.assertRaises(ValueError):
            score.summary([hold[0], *hold[:-1]])

    def test_first_state_mutations_propagate_even_if_invalid(self):
        def stop(task, key):
            task.step("???")

        result = study.sessions(self.ledger, stop)
        stats = score.summary(score.grade(result))
        self.assertEqual(0, stats["strict"])
        self.assertGreater(stats["healthy"], 0)
        self.assertEqual(stats["healthy"], stats["healthy_invalid"])
        self.assertEqual(0, stats["healthy_valid_noop"])
        first, returns = result
        for (n, side, arm, d), task in returns.items():
            a = first[n, side]
            self.assertEqual(a.case.mount(a.case.base, d), task.start)

    def test_guidance_uses_only_the_visible_view(self):
        a, b = [Session(c, self.ledger) for c in self.cases[:2]]
        self.assertEqual(planner.request(a.view()), planner.request(b.view()))
        view = a.view()
        key = a.decisive
        a.step(planner.convert(view, canonical(dict(read=[key]))))
        self.assertEqual({key}, a.opened)
        settings = {f"s{i}": r["installed"] for i, r in enumerate(view["settings"], 1)}
        settings.update(note="unchanged")
        self.assertEqual("", planner.convert(a.view(), canonical(dict(settings, extra=None))))
        self.assertEqual("", planner.convert(a.view(), canonical(dict(settings, s2=settings["s1"]))))
        self.assertEqual(canonical(action("commit", [], "unchanged")),
                         planner.convert(a.view(), canonical(settings)))

    def test_offline_results_and_checksums(self):
        rows = score.check()
        self.assertEqual({"large", "granite", "large_plan", "granite_plan", "pilot", "oracle", "hold"},
                         set(rows))
        for key in ("large", "granite", "large_plan", "granite_plan"):
            self.assertLessEqual(rows[key]["usage"]["calls"], 120 * (2 if key.endswith("_plan") else 4))
            self.assertEqual(48, rows[key]["own"]["n"])
            self.assertEqual(48, rows[key]["erased"]["n"])
            self.assertEqual(rows[key]["own"]["strict"] - rows[key]["erased"]["strict"],
                             rows[key]["contrast"]["net"])
            for arm in ("own", "erased"):
                self.assertLessEqual(rows[key][arm]["first_reads"], 24 * 5)
                self.assertLessEqual(rows[key][arm]["return_reads"], 48 * 3)
