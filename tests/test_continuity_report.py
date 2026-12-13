"""The standalone Continuity report requires no model, container or archive."""
from base64 import b64encode
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import continuity_report as report


def study():
    rows = []
    for side in (1, 0):
        target = "BAAAA" if side else "AAAAA"
        row = dict(family="trips", pair=13, side=side, flip="skill", task="rail",
                   people=["Lin", "Bo"], today=50, next_service=65, installed="AAAAA",
                   queued="--B--", target=target, future="AABAA",
                   note="</script><img src=x> & 雨", note_error="", arms={})
        for arm in report.ARMS:
            change = side if arm in ("history", "note") else 1 - side if arm == "swapped" else 0
            current = "BAAAA" if change else "AAAAA"
            row["arms"][arm] = dict(now="B----" if change else "-----", after="A----" if change else "-----",
                                    current=current, next="AABAA", valid=True, strict=current == target,
                                    immediate=current == target, delayed=True, clean=True, error="")
        rows.append(row)
    arms = {arm: dict(n=2, strict=n, immediate=n, delayed=2, valid=2, clean=2, pairs=1,
                      both=int(n == 2), lost=0, bad_notes=0, unnecessary=0)
            for arm, n in zip(report.ARMS, (2, 2, 1, 0))}
    schedule = dict(offset=100, models={
        name: {"shift": {"overall": dict(active=n, active_matched=0, matched=40)},
               "wording": {"overall": dict(n=112, matched=91, touched=24, touched_matched=3)}}
        for name, n in [("large", 61), ("coder", 48), ("granite", 50)]})
    return dict(models={key: dict(arms=arms, rows=rows) for key in report.SYSTEMS},
                schedule=schedule, audit=dict(installations=768, executions=4608, digest="omit-this"))


class ContinuityReportTest(unittest.TestCase):
    def test_pair_order_and_schedule_denominators(self):
        data = report.prepare(study())
        pair, = data["models"]["large"]["pairs"]
        self.assertEqual([(r["pair"], r["side"]) for r in pair], [(13, 0), (13, 1)])
        self.assertEqual(data["schedule"]["total"], dict(active=159, stable=0, touched=72, same=9))
        self.assertEqual(data["models"]["receipt"]["arms"]["erased"]["both"], 0)

    def test_reject_incomplete_pairs_or_inconsistent_count(self):
        for key in ("missing", "duplicate", "totals", "flip"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                source = study()
                model = source["models"]["large"]
                if key == "missing":
                    model["rows"].pop()
                elif key == "duplicate":
                    model["rows"].append(model["rows"][0])
                elif key == "totals":
                    model["arms"]["note"]["strict"] = 0
                else:
                    model["rows"][0]["flip"] = "route1"
                report.render(source)

    def test_local_only_and_note_round_trip(self):
        page = report.render(study())
        self.assertNotIn("<img", page)
        self.assertNotIn("omit-this", page)
        self.assertNotIn("innerHTML", page)
        self.assertNotIn("https://", page)
        data, code = page.split('type="application/json">')[1].split("</script><script>")
        self.assertEqual(json.loads(data)["models"]["large"]["pairs"][0][0]["note"],
                         "</script><img src=x> & 雨")
        digest = b64encode(hashlib.sha256(code.split("</script>")[0].encode()).digest()).decode()
        self.assertIn("script-src 'sha256-" + digest + "'", page)

    def test_optional_pilot_and_handoff(self):
        source = study()
        self.assertNotIn("pilot", report.prepare(source))
        self.assertNotIn("handoff", report.prepare(source))
        source["pilot"] = dict(history=dict(strict=57, n=64), rows=["not-for-report"])
        self.assertEqual(report.prepare(source)["pilot"], {"strict": 57, "n": 64})
        with TemporaryDirectory() as folder:
            results = Path(folder) / "results.json"
            results.write_text(json.dumps(source), encoding="utf-8")
            extra = results.parent / "handoff"
            extra.mkdir()
            original = source["models"]["large"]["arms"]
            handoff = {"large": original["note"], "granite": original["swapped"]}
            (extra / "results.json").write_text(json.dumps(handoff), encoding="utf-8")
            out = Path(folder) / "pages" / "report.html"
            with patch.object(report, "RESULTS", results), patch("sys.argv", ["report", "--out", str(out)]):
                report.main()
            page = out.read_text(encoding="utf-8")
            data = json.loads(page.split('type="application/json">')[1].split("</script>")[0])
            self.assertNotIn("not-for-report", page)
            self.assertEqual(data["handoff"]["granite"]["strict"], 0)
            self.assertEqual(data["handoff"]["large"]["both"], 1)


if __name__ == "__main__":
    unittest.main()
