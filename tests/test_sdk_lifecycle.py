"""The SDK report must explain service failures beyond the visible decisions."""

from __future__ import annotations

import re
import unittest
from html import unescape

from upkeepbench.sdk import Benchmark, available, page


def checkpoint(html, day):
    marker = f'data-day="{day}"'
    return unescape(html.split(marker, 1)[1].split("</details>", 1)[0])


@unittest.skipUnless("joint" in available(), "joint is not installed")
class JointEvidenceTests(unittest.TestCase):
    def test_unattended_day_is_visible_even_if_every_decision_passes(self):
        bench = Benchmark("joint")
        doc = bench.run(policy="delay", cases=["rewind-skill"])
        (episode,) = doc["episodes"]
        self.assertTrue(all(step["passed"] for step in episode["steps"] if step["terminal"]))
        html = bench.report(doc)
        self.assertEqual(
            re.findall(r'data-day="(\d+)"', html),
            [str(tick["day"]) for tick in episode["final"]["calendar"]] + ["90"],
        )
        self.assertEqual(re.findall(r'data-day="(\d+)" open', html), ["57"])
        bad = checkpoint(html, 57)
        self.assertIn("D57 · Unattended · scanner", bad)
        self.assertIn("D57 → van", bad)
        self.assertIn("D57 → barn", bad)
        self.assertIn("Café", bad)
        self.assertEqual(bad.count("Empty output"), 2)
        self.assertIn("Passed", checkpoint(html, 50))
        self.assertIn("Passed", checkpoint(html, 64))
        self.assertLess(html.index('data-day="57"'), html.index("Maintenance actions"))
        for key in ("calendar", "owner_expected", "peer_expected", "profile_ok", "schedule_ok"):
            self.assertIn(f"&quot;{key}&quot;", html)

    def test_scanner_only_leaves_perfect_mail_but_fails_the_final_check(self):
        bench = Benchmark("joint")
        doc = bench.run(policy="scanner-only", cases=["clean"])
        html = bench.report(doc, lang="zh")
        self.assertEqual(re.findall(r'data-day="(\d+)" open', html), ["90"])
        final = checkpoint(html, 90)
        self.assertIn("此项不发信", final)
        self.assertIn("旧版卡 · 含备注", final)
        self.assertIn("扫描卡 · 三列", final)
        self.assertIn("Gate, east", final)
        self.assertIn("Canal quay", final)
        self.assertEqual(final.count("未生成记录"), 2)
        self.assertIn("失效读卡器数<b>1</b>", html)
        self.assertIn("reader_failures=1", page.summary("joint", doc))
        self.assertIn("probes", html)
        self.assertNotIn("<script", html)

    def test_duplicate_is_traced_to_original_week_and_actual_issue_day(self):
        bench = Benchmark("joint")
        doc = bench.run(policy="rollback", cases=["rewind-all"])
        html = bench.report(doc)
        for day in (36, 43):
            panel = checkpoint(html, day)
            self.assertIn("Owner · Duplicate", panel)
            self.assertIn("Teammate · Duplicate", panel)
            self.assertIn(f"D{day} → van", panel)
            self.assertIn("D50 → van", panel)
            self.assertIn("D50 → office", panel)
        sync = checkpoint(html, 50)
        self.assertIn("Also sent today for D36, D43", sync)
        self.assertIn("D50 → barn", sync)
        self.assertIn("D50 → office", sync)
        self.assertIn("Teammate settings changed", sync)


@unittest.skipUnless("skills" in available(), "skills is not installed")
class SkillEvidenceTests(unittest.TestCase):
    def test_visible_owner_example_and_peer_failure_are_shown_together(self):
        bench = Benchmark("skills")
        doc = bench.run(policy="rollback", cases=["interrupted"])
        self.assertEqual(doc["summary"]["visible_ok"], 4)
        html = bench.report(doc)
        restored = checkpoint(html, 30)
        self.assertIn("Owner · Example 1 · classic", restored)
        self.assertIn("Teammate · Example 1 · classic", restored)
        self.assertIn('"Dune", "20"', restored)
        self.assertIn('"Dune", "2029-05-10"', restored)
        self.assertIn("Teammate settings changed", restored)
        self.assertIn("D60 · Unattended", checkpoint(html, 60))
        self.assertIn("New card", checkpoint(html, 60))

    def test_external_action_is_only_text(self):
        bench = Benchmark("skills")
        doc = bench.run(lambda _: {"action": "</summary><script>1</script>"}, cases=["healthy"])
        html = bench.report(doc, lang="zh")
        self.assertIn("&lt;/summary&gt;&lt;script&gt;1&lt;/script&gt;", html)
        self.assertNotIn("<script", html)
        self.assertIn("操作无效", checkpoint(html, 1))
        self.assertIn("Content-Security-Policy", html)


@unittest.skipUnless("environment" in available(), "environment is not installed")
class EnvironmentEvidenceTests(unittest.TestCase):
    def test_first_success_can_be_duplicated_and_route_can_be_reverted(self):
        bench = Benchmark("environment")
        doc = bench.run(policy="rollback", cases=["timer-after_index-after_rewind"], cold=False)
        html = bench.report(doc)
        self.assertIn('First delivery <span class="pass">Passed', html)
        self.assertIn("digest · +120s · Duplicate", html)
        self.assertIn("+120s → robin", html)
        self.assertIn("+130s → robin", html)
        self.assertIn("+600s → field", html)
        self.assertIn("+600s → desk", html)
        self.assertIn('Protected settings <span class="miss">Failed', html)

    def test_missing_slot_is_not_hidden_by_mailbox_only_evidence(self):
        bench = Benchmark("environment")
        doc = bench.run(policy="hold", cases=["timer-before_index-after_intact"], cold=False)
        html = bench.report(doc, lang="zh")
        self.assertIn("+120s → robin", html)
        self.assertIn("<td>未投递</td>", html)
        self.assertIn("<td>不应投递</td>", html)


if __name__ == "__main__":
    unittest.main()
