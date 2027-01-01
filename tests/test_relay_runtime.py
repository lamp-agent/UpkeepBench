"""Run the Relay cache and replay checks without launching Docker or candidate code."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest import TestCase
from unittest.mock import patch

from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.execute import IMAGE
from upkeepbench.lab.guest import canonical, parse
from upkeepbench.relay import runtime


def item(version=0, source="unchanged", count=2):
    files = {"skill.py": source, "memory.json": "{}", "bindings.json": "{}"}
    return "width", version, files, [{"job": i} for i in range(count)]


def run(labels, lock, files, jobs, cache):
    return [{"value": {"batch": labels[0], "job": job["job"]}} for job in jobs]


class RuntimeTests(TestCase):
    def setUp(self):
        mock = patch.object(runtime, "run_pinned", side_effect=run)
        self.run_pinned = mock.start()
        self.addCleanup(mock.stop)

    def test_exact_inputs_and_immutable_first_use_order(self):
        live = runtime.Runtime(cache=Path("wheels"))
        a, b, c = item(0), item(1), item(0, "different")
        d = deepcopy(a)
        d[3].reverse()
        e = deepcopy(a)
        e[2]["bindings.json"] = '{"owner":"changed"}'
        answers = live.batch([b, a, b, c, d, e, item(count=1)])
        self.assertEqual(self.run_pinned.call_count, 6)
        self.assertEqual(answers[0], answers[2])
        self.assertNotEqual(answers[0], answers[1])
        self.assertEqual(answers[4], list(reversed(answers[1])))
        app = runtime.module("width")
        self.run_pinned.assert_any_call([app.PAIR[1]], app.LOCK, b[2], b[3], Path("wheels"))
        source = live.export()[0]["source"]
        self.assertEqual(source["wheel"], app.PAIR[1])
        self.assertEqual(source["sha256"], app.LOCK[app.PAIR[1]][2])
        self.assertEqual(source["image"], IMAGE)
        self.assertEqual(source["inputs"], hash_value([b[2],b[3]]))
        self.assertNotIn("unchanged", canonical(live.export()))
        answers[0][0]["value"]["job"] = 99
        live.export()[0]["outputs"].clear()
        self.assertEqual(live.batch([b])[0], answers[2])
        self.assertEqual(self.run_pinned.call_count, 6)
        self.assertEqual(live.counts(), {"containers": 6, "jobs": 11})
        self.assertEqual(live.batch([]), [])

    def test_ledger_replay_is_offline_and_checks_complete_coverage(self):
        a, b = item(), item(1)
        live = runtime.Runtime()
        expected = live.batch([a, b, a])
        logs = parse(canonical(live.export()))
        self.run_pinned.reset_mock()
        offline = runtime.Runtime(records=logs)
        logs[0]["outputs"].clear()
        with self.assertRaisesRegex(ValueError, "order"):
            offline.batch([b])
        self.assertEqual(offline.batch([a]), expected[:1])
        with self.assertRaisesRegex(ValueError, "unused"):
            offline.export()
        self.assertEqual(offline.batch([b,a]), expected[1:])
        self.assertEqual(offline.export(), live.export())
        self.assertEqual(offline.counts(), live.counts())
        with self.assertRaisesRegex(ValueError, "ended"):
            offline.batch([item(count=3)])
        with self.assertRaisesRegex(ValueError, "ended"):
            runtime.Runtime(records=[]).batch([a])
        self.run_pinned.assert_not_called()

    def test_altered_input_results_and_metadata_rejected(self):
        live = runtime.Runtime()
        live.batch([item()])
        self.run_pinned.reset_mock()
        for mutation in ("extra", "missing", "pin", "count", "content", "malformed", "timeout", "digest"):
            logs = live.export()
            row = logs[0]
            if mutation == "extra":
                row["secret"] = "unrecognized field"
            elif mutation == "missing":
                del row["digest"]
            elif mutation == "pin":
                row["source"]["sha256"] = "changed"
            elif mutation == "count":
                row["outputs"].pop()
            elif mutation == "content":
                row["outputs"][0]["value"]["job"] = 9
            elif mutation == "malformed":
                row["outputs"][0] = {"value": None, "error": "skill failed"}
            elif mutation == "timeout":
                row["outputs"][0] = {"error": "timeout"}
            else:
                row["digest"] = "changed"
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                runtime.Runtime(records=logs).batch([item()])
        self.run_pinned.assert_not_called()

    def test_only_skill_errors_are_observations(self):
        self.run_pinned.return_value = None
        outputs = [{"error": "skill failed", "detail": "Traceback\n  File /tmp/x\nTypeError: bad object at 0xFA132"},
                   {"error": "skill failed", "detail": "FileNotFoundError: [Errno 2] '/tmp/r42/data'"},
                   {"error": "skill failed", "detail": "not an exception"},
                   {"error": "oversize output"}, {"error": "invalid output JSON"},
                   {"error": "invalid UTF-8"}, {"value": None}]
        self.run_pinned.side_effect = [outputs]
        live = runtime.Runtime()
        sample = item(count=len(outputs))
        actual, = live.batch([sample])
        self.assertEqual(actual[0]["detail"], "TypeError: bad object at <address>")
        self.assertEqual(actual[1]["detail"], "FileNotFoundError")
        self.assertEqual(actual[2]["detail"], "skill failed")
        self.assertEqual(actual[3:], outputs[3:])
        self.assertNotIn("/tmp/",canonical(live.export()))
        self.assertEqual(runtime.Runtime(records=live.export()).batch([sample]), [actual])
        for result in ([{"error":"timeout"}], [{"error":"worker failure"}], [], RuntimeError("Docker")):
            self.run_pinned.side_effect = [result]
            bad = runtime.Runtime()
            with self.assertRaises(RuntimeError):
                bad.batch([item(count=1)])
            self.assertEqual(bad.export(), [])

    def test_resume_only_valid_completed_jobs(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "batches"
            a, b = item(), item(1)
            self.run_pinned.side_effect = [[{"value": 1}]*2, RuntimeError("Docker")]
            first = runtime.Runtime(resume=root, workers=1)
            with self.assertRaises(RuntimeError):
                first.batch([a,b])
            self.assertEqual(first.export(), [])
            stored, = root.glob("*.json")
            self.run_pinned.side_effect = run
            self.run_pinned.reset_mock()
            resumed = runtime.Runtime(resume=root)
            self.assertEqual(resumed.batch([b,a])[1], [{"value":1}]*2)
            self.assertEqual(self.run_pinned.call_count, 1)
            self.assertEqual(resumed.counts(), {"containers": 2, "jobs": 4})
            row = parse(stored.read_bytes())
            row["outputs"][0]["value"] = 9
            stored.write_text(canonical(row), encoding="utf8")
            with self.assertRaises(ValueError):
                runtime.Runtime(resume=root).batch([a])
            with self.assertRaises(ValueError):
                runtime.Runtime(resume=root, records=[])
            self.assertEqual(self.run_pinned.call_count, 1)

    def test_concurrent_distinct_installations_and_repeated_callers(self):
        sync = Barrier(2, timeout=15)
        def parallel(*args):
            sync.wait()
            return run(*args)
        self.run_pinned.side_effect = parallel
        live = runtime.Runtime(workers=2)
        work = [item(), item(1), item(1)]
        with ThreadPoolExecutor(max_workers=2) as pool:
            a, b = pool.map(live.batch, [work,work])
        self.assertEqual(a,b)
        self.assertEqual(self.run_pinned.call_count,2)
        self.assertEqual([r["source"]["version"] for r in live.export()], [0,1])

    def test_bad_inputs_fail_before_workers(self):
        with self.assertRaises(ValueError):
            runtime.Runtime(workers=True)
        for bad in [item(True), item(2), item(count=0), ("unknown",0,{},[{}]),
                    ("width",0,{},[{}]), ("width",0,item()[2],["bad request"])]:
            with self.assertRaises(ValueError):
                runtime.Runtime().batch([item(),bad])
        self.run_pinned.assert_not_called()
