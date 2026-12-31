import unittest
from copy import deepcopy

from upkeepbench.autonomy import pilot as service
from upkeepbench.compare import as_run, compare_runs
from upkeepbench.joint import pilot as weekly
from upkeepbench.lab.catalog import hash_value


def invalid(index, body):
    return {
        "request": hash_value(body),
        "reply": {
            "content": "{",
            "finish": "length",
            "usage": {"prompt_tokens": 80, "completion_tokens": 5, "elapsed_ms": 0},
        },
    }


class PilotComparisons(unittest.TestCase):
    def test_distinct_models_with_identical_bad_decisions_remain_identifiable(self):
        for module, plan in (
            (service, service.plan()),
            (weekly, weekly.plan(["clean"])),
        ):
            with self.subTest(protocol=plan["schema"]):
                actor = {
                    "weights_sha256": "1" * 64,
                    "device": "cpu",
                    "server": "fixture",
                }
                original, expanded = module.assemble(plan, actor, invalid)
                changed = deepcopy(original)
                changed["identity"].update(weights_sha256="a" * 64, device="cuda")
                changed["digest"] = hash_value(
                    {k: v for k, v in changed.items() if k != "digest"}
                )
                report = compare_runs(original, changed)
                self.assertEqual(report["status"], "clear")
                self.assertEqual(report["summary"]["paths"]["both"], 0)
                self.assertEqual(
                    report["budget"]["tokens_per_call"], plan["tokens_per_call"]
                )
                self.assertEqual(
                    report["environment"]["pilot_protocol"], plan["protocol"]
                )
                left, right = report["actors"]["base"], report["actors"]["candidate"]
                self.assertEqual(left["result_digest"], right["result_digest"])
                self.assertNotEqual(left["source_digest"], right["source_digest"])
                self.assertEqual(
                    left["usage"]["prompt_tokens"], len(original["records"]) * 80
                )
                self.assertEqual((left["device"], right["device"]), ("cpu", "cuda"))
                self.assertEqual(right["name"], "a" * 64)
                with self.assertRaisesRegex(ValueError, "schemas"):
                    compare_runs(expanded, changed)
                changed["usage"]["completion_tokens"] = 0
                with self.assertRaises(ValueError):
                    as_run(changed)

    def test_unsupported_design_is_not_a_legacy_run(self):
        for design in (None, {}, {"schema": ["bad"]}, {"schema": "anything/1"}):
            with self.assertRaises(ValueError):
                as_run({"design": design, "records": []})
