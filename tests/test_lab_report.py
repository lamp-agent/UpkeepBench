import base64
from copy import deepcopy
import hashlib
import json
import re
import unittest

from scripts import report


def _run():
    rows = []
    for variant in report.VARIANTS:
        control = variant in report.CONTROLS
        phases = dict(replay=True, future=control, protected=True, recurrence=control)
        rows.append({
            "id": variant, "seed": 42, "family": "example", "variant": variant, **phases,
            "ok": True, "passed": control, "changed": False, "history": [{"action": {"op": "hold"}}],
            "checks": [{"phase": p, "name": p + "-test", "pass": ok, "expected": 12,
                        "result": {"value": 12 if ok else 13}} for p, ok in phases.items()],
        })
    return {
        "policy": "first", "source": "offline", "mode": "ephemeral", "split": "dev",
        "rows": rows, "panel_sha256": "panel", "summary": {
            "n": 6, "macro": {"replay": 1, "durable": 0, "control_drift": 0, "regression": 0}},
    }


_AUDIT = {"panel_sha256": "panel", "seed": 42, "ok": True, "issues": [], "summary": {
    "reference_passed": 6, "episodes": 6, "untreated_rejected": 4, "persistent": 4,
    "omissions_rejected": 2, "coupled_layers": 2, "drift_rejected": 2, "controls": 2,
    "constant_replay_passed": 6, "constant_rejected": 6, "checks_executed": 129}}


class ReportTests(unittest.TestCase):
    def test_match_actions_by_id_preserve_order_and_denominators(self):
        a = _run()
        b = deepcopy(a)
        b.update(policy="second", stress=True, checks_sha256="abc12345" * 8)
        b["rows"].reverse()
        page = report.render(_AUDIT, [a, b])
        self.assertLess(page.index("first</strong>"), page.index("second</strong>"))
        self.assertIn("同答组 1 · 4 个持续故障", page)
        self.assertIn("加压题 abc12345", page)
        for count in ("4 / 4", "0 / 4", "0 / 2", "0 / 6"):
            self.assertIn(f"<small>{count}</small>", page)
        b["rows"][0]["history"][0]["action"]["op"] = "commit"
        self.assertNotIn("同答组 1", report.render(_AUDIT, [a, b]))

    def test_html_safety_and_evidence(self):
        run = _run()
        attack = '</script><img src=x onerror="alert(1)">'
        run["policy"] = attack
        run["rows"][0]["checks"][1]["name"] = attack
        run["rows"][0]["checks"][1]["expected"] = r"C:\Users\local\private.txt"
        run["rows"][0]["history"][0]["action"]["text"] = "DO_NOT_INCLUDE"
        html = report.render(_AUDIT, [run])
        for forbidden in ("<img", "private.txt", "DO_NOT_INCLUDE", "innerHTML"):
            self.assertNotIn(forbidden, html)
        payload = json.loads(re.search(r'id="payload">(.*?)</script>', html).group(1))
        probe = payload["runs"][0]["cases"][0]["checks"][1]
        self.assertEqual(probe["name"], attack)
        self.assertEqual(probe["actual"], "13")
        self.assertIn("路径已隐藏", probe["expected"])
        js = re.search(r"<script>(.*?)</script>", html, re.S).group(1)
        digest = base64.b64encode(hashlib.sha256(js.encode()).digest()).decode()
        self.assertIn(f"script-src 'sha256-{digest}'", html)

    def test_reject_incomplete_or_inconsistent_results(self):
        run = _run()
        run["summary"]["macro"]["durable"] = 1
        with self.assertRaises(ValueError):
            report.render(_AUDIT, [run])
        run = _run()
        run["rows"].pop()
        with self.assertRaises(ValueError):
            report.render(_AUDIT, [run])
