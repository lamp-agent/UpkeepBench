import base64
import hashlib
from itertools import product
import json
import re
import unittest

from scripts import upgrade_report as report


def _study():
    rows = []
    for family, seed, bits, policy in product(report.LIBRARIES, report.SEEDS, report.CONDITIONS,
                                              report.POLICIES):
        upgrade, switch = bits[0] == "1", bits[1] == "1"
        edits = (["skill.py"] if upgrade else []) + (["memory.json", "bindings.json"] if switch else [])
        rows.append(dict(id=f"{family}-{seed}-{bits}", family=family, seed=seed, upgrade=upgrade,
                         switch=switch, policy=policy, valid=True, error="", tokens=24,
                         live=True, rollback=True if upgrade else None, protected=True,
                         settings_ok=True, changed=edits, success=True))
    return {"rows": rows}


class UpgradeReportTests(unittest.TestCase):
    def test_matched_outcomes_and_applicable_denominators(self):
        study = _study()
        rows = study["rows"]
        rows[0].update(changed=["skill.py"], success=False)
        rows[4].update(rollback=False, success=False)
        rows[5].update(settings_ok=False, success=False)
        rows[12].update(valid=False, live=False, rollback=False, success=False)
        rows[13].update(protected=False, success=False)
        rows.reverse()
        cases = report.paired(rows)
        self.assertEqual(len(cases), 32)
        self.assertEqual([c["pair"] for c in cases[:4]], ["large", "neither", "both", "neither"])
        self.assertEqual(report._score(cases, "small"), (29, 32))
        self.assertEqual(report._score(cases, "small", "invalid"), (1, 32))
        self.assertEqual(report._score(cases, "small", "rollback"), (14, 16))
        self.assertEqual(report._score(cases, "small", "lost"), (1, 15))
        self.assertEqual(report._score(cases, "small", "drift"), (1, 8))
        self.assertEqual(report._score(cases, "large", "settings"), (1, 32))
        self.assertEqual(report._score(cases, "large", "harm"), (1, 32))

    def test_no_evidence_is_distinct_from_zero(self):
        rows = _study()["rows"]
        for r in rows:
            r.pop("settings_ok")
            if r["upgrade"]:
                r.update(valid=False, success=False, live=None, rollback=None, protected=None)
        cases = report.paired(rows)
        self.assertEqual(report._score(cases, "large", "settings"), (0, 0))
        self.assertEqual(report._score(cases, "large", "lost"), (0, 0))
        self.assertEqual(report._pct(0, 0), "—")
        self.assertEqual(report._pct(0, 8), "0%")

    def test_reject_unpaired_or_contradictory_records(self):
        rows = _study()["rows"]
        for bad in (rows[:-1], rows + rows[:1], [{**rows[0], "id": "wrong"}, *rows[1:]],
                    [{**rows[0], "settings_ok": False}, *rows[1:]],
                    [{**rows[0], "rollback": True}, *rows[1:]]):
            with self.assertRaises(ValueError):
                report.paired(bad)

    def test_escaped_evidence_and_script_hash(self):
        study = _study()
        study["rows"][0].update(valid=False, success=False,
                                error='</script><img src=x>\nFile "C:\\Users\\dev\\secret.py"',
                                prompt="private instructions")
        html = report.render(study)
        for word in ("<img", "secret.py", "private instructions", "innerHTML", "https://"):
            self.assertNotIn(word, html)
        data = json.loads(re.search(r'type="application/json">(.*?)</script>', html).group(1))
        error = data["cases"][0]["runs"]["small"]["error"]
        self.assertIn("</script><img src=x>", error)
        self.assertIn("路径已隐藏", error)
        self.assertEqual([c["condition"] for c in data["cases"][:4]], ["00", "10", "01", "11"])
        js = re.search(r"<script>(.*?)</script>", html, re.S).group(1)
        digest = base64.b64encode(hashlib.sha256(js.encode()).digest()).decode()
        self.assertIn(f"script-src 'sha256-{digest}'", html)
