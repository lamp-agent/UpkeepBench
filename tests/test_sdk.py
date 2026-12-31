"""Use public packets, then reopen the same evidence with the original engine."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from upkeepbench import autonomy
from upkeepbench.followup import study as followup
from upkeepbench.sdk import AgentError, Benchmark, available, main
from upkeepbench.sdk.starter import decide

ONE = {"panel": "mail-digest", "cues": ["ordinary"], "histories": ["exception"]}
FOLLOW = {"case": "first-11-invoices-1111-after-none/Quinn"}


def cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main([str(x) for x in argv])
    return code, out.getvalue(), err.getvalue()


class PublicInterface(unittest.TestCase):
    def test_top_level_and_offline_comparison(self):
        from upkeepbench import Benchmark as PublicBenchmark
        from upkeepbench.compare import compare_runs

        self.assertIs(PublicBenchmark, Benchmark)
        bench = PublicBenchmark("autonomy")
        baseline = bench.run(policy="selective", **ONE)
        adapter = bench.run(agent=decide, **ONE)
        diff = compare_runs(baseline, adapter)
        self.assertEqual(diff["status"], "regression")
        self.assertEqual(diff["summary"]["paths"]["lost"], 1)
        self.assertEqual(diff["summary"]["new_damage"], 0)
        self.assertEqual(compare_runs(adapter, baseline)["status"], "clear")

    def test_callable_uses_only_public_information_and_returns_native_run(self):
        packets = []

        def my_agent(packet):
            self.assertEqual(set(packet), {"order", "lookups", "remaining", "costs"})
            self.assertTrue(
                set(packet["order"]).isdisjoint({"history", "case", "target", "goal", "metrics"})
            )
            packets.append(packet)
            action = decide(packet)
            packet.clear()
            return action

        bench = Benchmark("autonomy")
        doc = bench.run(agent=my_agent, **ONE)
        self.assertEqual(len(packets), 2)
        self.assertEqual(doc, autonomy.run(actor=decide, selection=ONE))
        self.assertEqual(bench.inspect(doc), doc)
        self.assertFalse(doc["episodes"][0]["passed"])
        self.assertIsNone(doc["policy"])

    def test_controls_and_selectors(self):
        bench = Benchmark()
        expected = autonomy.run(policy="selective", selection=ONE)
        self.assertEqual(bench.run(selection=ONE), expected)
        self.assertEqual(bench.run(policy="selective", **ONE), expected)
        self.assertEqual(bench.run(agent="selective", **ONE), expected)
        self.assertEqual(Benchmark.from_report(expected).name, "autonomy")
        with self.assertRaises(ValueError):
            Benchmark.from_report({"schema": "os.system"})
        with self.assertRaises(ValueError):
            Benchmark("unregistered.study")
        with self.assertRaises(ValueError):
            Benchmark("followup").inspect(expected)
        for bad in (
            {"agent": decide, "policy": "selective"},
            {"agent": object()},
            {"policy": "missing"},
            {"selection": ONE, "panel": "all"},
            {"wrong": "field"},
            {"timeout": 1},
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                bench.run(**bad)

    def test_bad_json_is_a_transport_error_but_an_unknown_action_is_scored(self):
        bench = Benchmark()
        for bad in ([], None, {"a": float("inf")}, {"s": "\ud800"}, {"x": "a" * 65536}):
            with self.assertRaises(AgentError):
                bench.run(agent=lambda packet: bad, **ONE)
        doc = bench.run(agent=lambda packet: {"action": "</pre><script>1</script>"}, **ONE)
        self.assertEqual(doc["summary"]["by_cue"]["ordinary"]["invalid"], 2)
        page = bench.report(doc, lang="zh")
        self.assertIn("动作和后果", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertNotIn("<script>", page)
        self.assertIn("new_damage", page)
        self.assertIn("Content-Security-Policy", page)
        with self.assertRaises(ValueError):
            bench.report(doc, lang="unknown")

    def test_followup_preserves_pairs_and_diagnostic_denominators(self):
        bench = Benchmark("followup")
        doc = bench.run(**FOLLOW, cold=False)
        self.assertEqual(doc, followup.run(policy="once", cohort=FOLLOW, cold=False))
        self.assertEqual(doc["summary"]["lost_jobs"], 3)
        page = bench.report(doc)
        self.assertIn("Applied arms passed", page)
        self.assertIn("withheld", page)

        def actor(packet):
            return {"set": {}}

        self.assertEqual(
            bench.run(actor, cold=False, **FOLLOW), followup.run(actor=actor, cold=False, cohort=FOLLOW)
        )

    def test_other_studies_when_installed(self):
        for name in ("skills", "environment", "joint"):
            if name not in available():
                continue
            with self.subTest(name=name):
                bench = Benchmark(name)
                module = __import__(f"upkeepbench.{name}", fromlist=["run"])
                options = {"cases": [next(iter(module.CASES))]}
                if name != "skills":
                    options["cold"] = False
                doc = bench.run(policy="hold", **options)
                self.assertEqual(doc, module.run(policy="hold", **options))
                self.assertIn(doc["schema"], bench.report(doc))
                self.assertEqual(
                    bench.run(lambda packet: {"action": "hold"}, **options),
                    module.run(actor=lambda packet: {"action": "hold"}, **options),
                )
                with self.assertRaises(ValueError):
                    bench.run(panel="calibration")

    def test_doctor_init_run_inspect_and_report(self):
        code, text, err = cli("doctor")
        self.assertEqual(code, 0, err)
        self.assertIn("Offline replay OK", text)
        with tempfile.TemporaryDirectory() as tmp:
            agent = Path(tmp, "my client.py")
            path = Path(tmp, "run results", "demo.json")
            output = path.with_suffix(".html")
            self.assertEqual(cli("init", agent)[0], 0)
            self.assertEqual(cli("init", agent)[0], 2)
            args = ["run", "autonomy", "--panel", "mail-digest", "--cue", "ordinary", "--out", path]
            code, text, err = cli(*args, "--client", agent)
            self.assertEqual(code, 0, err)
            self.assertIn("13/14", text)
            self.assertEqual(cli(*args, "--client", agent)[0], 2)
            doc = json.loads(path.read_text(encoding="utf8"))
            self.assertEqual(
                doc, autonomy.run(actor=decide, selection={"panel": "mail-digest", "cues": ["ordinary"]})
            )
            self.assertEqual(doc, Benchmark.from_report(path).inspect(path))
            self.assertIn("Replay OK", cli("inspect", path)[1])
            self.assertEqual(cli("report", path, "--out", output)[0], 0)
            self.assertEqual(output.read_text(encoding="utf8"), Benchmark().report(path))
            self.assertEqual(cli("report", path, "--out", output)[0], 2)
            alt = Path(tmp, "external.json")
            code, text, err = cli(*args[:-1], alt, "--command", sys.executable, "-IBu", agent)
            self.assertEqual(code, 0, err)
            self.assertEqual(path.read_bytes(), alt.read_bytes())

    def test_inspect_and_report_replay_before_rendering(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp, "tampered.json")
            output = bad.with_suffix(".html")
            doc = Benchmark().run(**ONE)
            doc["episodes"][0]["passed"] = False
            bad.write_text(json.dumps(doc), encoding="utf8")
            self.assertEqual(cli("inspect", bad)[0], 2)
            self.assertEqual(cli("report", bad, "--out", output)[0], 2)
            self.assertFalse(output.exists())
            bad.write_text('{"schema":"a","schema":"b"}', encoding="utf8")
            self.assertEqual(cli("inspect", bad)[0], 2)
            with self.assertRaises(FileExistsError):
                Benchmark().run(agent=lambda _: self.fail("existing path"), out=bad, **ONE)
