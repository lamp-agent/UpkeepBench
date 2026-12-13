"""Only trusted reference jobs may be retried after infrastructure timeouts."""
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from time import sleep
from unittest import TestCase
from unittest.mock import patch

from upkeepbench.lab import execute, guest
from upkeepbench.lab.spec import LAYERS


class FixtureCapacity(TestCase):
    jobs = [({k: "fixture" for k in LAYERS}, {"x": 5})]
    timeout = {"error": "skill timeout"}

    def test_only_fixture_timeout_has_one_retry(self):
        with patch.object(execute, "_one", side_effect=[self.timeout, {"value": 9}]) as start:
            with self.assertWarnsRegex(RuntimeWarning, "Retrying once"):
                self.assertEqual(execute.execute(self.jobs, "fixture"), [{"value": 9}])
            self.assertEqual(start.call_count, 2)
            self.assertEqual(start.call_args_list[0].args, start.call_args_list[1].args)
            self.assertEqual(start.call_args_list[0].kwargs, {})
            self.assertEqual(start.call_args_list[1].kwargs, {"timeout":30})
        with patch.object(execute, "_one", return_value=self.timeout) as start:
            with self.assertWarns(RuntimeWarning), self.assertRaisesRegex(RuntimeError, "no score"):
                execute.execute(self.jobs, "fixture")
            self.assertEqual(start.call_count, 2)

    def test_script_errors_and_candidate_timeouts_are_never_retried(self):
        for error in ("invalid output JSON", "skill failed", "result too large"):
            with patch.object(execute, "_one", return_value={"error": error}) as start:
                self.assertEqual(execute.execute(self.jobs, "fixture"), [{"error": error}])
                start.assert_called_once()
        with patch.object(execute, "_container", return_value=[self.timeout]) as docker:
            with patch.object(execute, "_one") as host:
                self.assertEqual(execute.execute(self.jobs, "docker"), [self.timeout])
            host.assert_not_called()
            docker.assert_called_once()

    def test_guest_invokes_each_skill_once_with_original_deadline(self):
        from io import BytesIO
        from types import SimpleNamespace
        import subprocess
        import sys

        input_stream = SimpleNamespace(buffer=BytesIO(guest.canonical(self.jobs).encode()))
        with patch.object(sys, "stdin", input_stream), patch("builtins.print") as output:
            with patch.object(guest.subprocess, "run", side_effect=subprocess.TimeoutExpired("skill", 3)) as start:
                guest._guest()
        start.assert_called_once()
        self.assertEqual(start.call_args.kwargs["timeout"], 3)
        output.assert_called_once_with(guest.canonical([self.timeout]))

    def test_nested_experiments_share_two_slots_and_keep_order(self):
        lock = Lock()
        active = maximum = 0

        def child(job):
            nonlocal active, maximum
            with lock:
                active += 1
                maximum = max(maximum, active)
            try:
                sleep(0.004)
                return {"value": job[1]["x"]}
            finally:
                with lock:
                    active -= 1
        with patch.object(execute, "_one", side_effect=child):
            with ThreadPoolExecutor(max_workers=5) as outer:
                jobs = [(self.jobs[0][0], {"x": i}) for i in range(8)]
                outputs = list(outer.map(lambda _: execute.execute(jobs, "fixture"), range(5)))
        self.assertLessEqual(maximum, 2)
        self.assertEqual(outputs, [[{"value": i} for i in range(8)]] * 5)
