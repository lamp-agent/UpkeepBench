import base64
from hashlib import sha256
from itertools import product
import json
import re
import unittest

from scripts import methods_report as report


def _counts(n=1):
    def arm(accepted):
        return {"categories": {"accepted": accepted*n, "shape": (14-accepted)*n},
                "accepted": accepted*n, "edits": 2*n, "tokens": 150*n}
    return {"n": 14*n, "improved": 4*n, "worsened": n, "both": 5*n, "neither": 4*n,
            "json": arm(6), "schema": arm(9)}


def _availability():
    def sample(n):
        def arm(accepted, changed):
            return {"categories": {"accepted": accepted*n, "rejected": (10-accepted)*n},
                    "accepted": accepted*n, "edits": changed*n, "tokens": 120*n,
                    "errors": {"no backup available": (10-accepted)*n}, "matches": n}
        return {"n": 10*n, "improved": 3*n, "worsened": n, "both": 4*n, "neither": 2*n,
                "schema": arm(5, 4), "dynamic": arm(7, 2)}
    return dict(overall=sample(8), first=sample(6), families={k: sample(1) for k in report.FAMILIES})


def _study(label="example-v2"):
    rows, totals = [], {}
    for method in report.METHODS:
        name = label if method == "direct" else label + "-" + method
        fixed = method != "direct"
        passed = {"direct": 0, "selective": 32, "whole": 24}[method]
        totals[name] = {"workflows": 8, "paths": 32, "complete": 8 if method == "selective" else 0,
                        "repaired": 8 if fixed else 0, "strict": passed, "service": passed,
                        "displaced": 16 if fixed else 0, "recovery_eligible": 16 if fixed else 0,
                        "recovered": max(0, passed-16)}
        for family in report.FAMILIES:
            profiles = [{"approved": a, "ready": fixed} for a in (True, False)]
            paths = []
            for a, loss in product((True, False), repeat=2):
                setting = not (a and loss and method == "whole")
                ok = fixed and setting
                error = "day 90 / wrong settings" if fixed else "day 9 / incompatible repair or settings"
                paths.append({
                    "approved": a, "loss": loss, "strict": ok, "error": "" if ok else error,
                    "displaced": fixed and loss, "recovery_eligible": fixed and loss,
                    "retained": ok, "protected": True,
                    "final": dict(valid=True, settings=setting, main=fixed, protected=True, ready=ok),
                })
            rows.append(dict(policy=name, seed=307, family=family, repaired=fixed,
                             profiles=profiles, paths=paths))
    return {"systems": {"totals": totals, "rows": rows},
            "format": {label: {"overall": _counts(8), "first": _counts(7),
                               "families": {k: _counts() for k in report.FAMILIES}}}}


class MethodsReportTests(unittest.TestCase):
    def test_dynamic_schema_separates_acceptance_and_edits(self):
        study = _study("coder")
        study["availability"] = {"coder": _availability()}
        data = report.prepare(study)
        followup = data["formats"][0]["availability"]
        result = followup["overall"]
        self.assertEqual((result["schema"]["accepted"], result["dynamic"]["accepted"]), (40, 56))
        self.assertEqual((result["schema"]["edits"], result["dynamic"]["edits"]), (32, 16))
        self.assertEqual((result["improved"], result["worsened"]), (24, 8))
        self.assertEqual(followup["first"]["n"], 60)
        self.assertEqual(data["systems"], report.prepare(_study("coder"))["systems"])
        study["availability"]["coder"]["families"]["papers"]["dynamic"]["edits"] = 0
        with self.assertRaises(ValueError):
            report.prepare(study)

    def test_transfer_labels_denominators_and_no_eligible_programs(self):
        study = _study("coder")
        self.assertNotIn('id="transfer"', report.render(study))
        study["transfer"] = {"totals": {
            "coder": dict(workflows=8, eligible=0, passed=0),
            "coder-selective": dict(workflows=8, eligible=8, passed=6),
            "reference": dict(workflows=8, eligible=8, passed=8),
        }}
        page = report.render(study)
        self.assertIn("<td>0 / 8</td><td>—</td>", page)
        self.assertIn("<td>8 / 8</td><td>6 / 8</td>", page)
        self.assertIn('<tfoot><tr><th scope="row">作者参考</th>', page)
        study["transfer"]["totals"]["coder"]["passed"] = 1
        with self.assertRaises(ValueError):
            report.render(study)

    def test_system_display_order_is_independent_of_input_and_scores(self):
        study = _study("coder")
        for model in ("extra", "granite", "large"):
            source = _study(model)["systems"]
            study["systems"]["totals"].update(source["totals"])
            study["systems"]["rows"].extend(source["rows"])
        result = report.prepare(study)
        self.assertEqual([m["name"] for m in result["systems"]],
                         [report.LABELS[k] for k in ("large", "granite", "coder")] + ["extra"])

    def test_independent_recovery_denominators_and_format_orientation(self):
        data = report.prepare(_study())
        self.assertEqual(data["systems"][0]["name"], "example-v2")
        runs = data["systems"][0]["runs"]
        self.assertEqual(runs["direct"]["recovery_eligible"], 0)
        self.assertEqual(runs["selective"]["recovered"], 16)
        self.assertEqual(runs["whole"]["recovered"], 8)
        self.assertEqual(runs["whole"]["flows"][0]["strict"], 3)
        self.assertIn("配置不符", runs["whole"]["flows"][0]["paths"][3]["reason"])
        fmt = data["formats"][0]
        self.assertEqual((fmt["overall"]["improved"], fmt["overall"]["worsened"]), (32, 8))
        self.assertEqual(fmt["first"]["n"], 98)
        self.assertNotIn("0 / 0", report.render(_study()))

    def test_final_service_can_pass_after_earlier_failure(self):
        study = _study()
        row = next(r for r in study["systems"]["rows"] if r["policy"].endswith("-selective"))
        row["paths"][0].update(strict=False, error="day 1 / healthy installation")
        study["systems"]["totals"][row["policy"]].update(strict=31, complete=7)
        result = report.prepare(study)["systems"][0]["runs"]["selective"]
        self.assertEqual((result["strict"], result["service"]), (31, 32))

    def test_reject_duplicated_branch_incorrect_totals_and_flipped_pairs(self):
        study = _study()
        study["systems"]["rows"][0]["paths"][0]["loss"] = False
        with self.assertRaises(ValueError):
            report.prepare(study)
        study = _study()
        study["systems"]["totals"]["example-v2"]["recovered"] = 1
        with self.assertRaises(ValueError):
            report.prepare(study)
        study = _study()
        study["format"]["example-v2"]["overall"].update(improved=8, worsened=32)
        with self.assertRaises(ValueError):
            report.prepare(study)

    def test_unknown_model_is_inert_and_optional_fields_are_optional(self):
        attack = "</script><img src=x>"
        study = _study(attack)
        del study["format"][attack]["first"]
        study["systems"]["rows"][0]["paths"][0]["error"] = r"C:\Users\private\sample.py"
        page = report.render(study)
        for token in ("<img", "innerHTML", "https://", "private"):
            self.assertNotIn(token, page)
        payload = re.search(r'type="application/json">(.*?)</script>', page).group(1)
        self.assertEqual(json.loads(payload)["systems"][0]["name"], attack)
        script = re.search(r"<script>(.*?)</script>", page, re.S).group(1)
        digest = base64.b64encode(sha256(script.encode()).digest()).decode()
        self.assertIn(f"script-src 'sha256-{digest}'", page)
