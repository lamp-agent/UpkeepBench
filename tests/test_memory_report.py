"""The offline report keeps the certified evidence and its denominators separate."""

import json
import re
import unittest
from base64 import b64encode
from hashlib import sha256
from pathlib import Path
from unittest.mock import MagicMock, patch

from scripts import memory_report as report
from upkeepbench.memory import design, engine, protocol


def example():
    """Small synthetic archive, independent of local run directories or a model server."""
    sample = {"traces": {}, "records": {}, "results": {}}
    rows = [row for row in protocol.cases() if row["id"].removesuffix("-reverse") == "invoices"]
    for name in ("repair", next(iter(design.PILOTS))):
        sample["traces"][name] = {
            root: {"scope": scope, "service": c["id"]} for root, c, scope in engine.roots(rows)
        }
        call = {"request": "a" * 64, "record": {"content": "{}", "finish": "stop"}}
        sample["records"][name] = {
            root: {root: [call], root + "-mirror": [call]} for root in sample["traces"][name]
        }
        jobs = len(sample["traces"][name])
        harmed = 2 if name == "repair" else 0
        result = sample["results"][name] = {
            "opening": {
                "jobs": jobs,
                "harmed": harmed,
                "delivered": 5,
                "owner_ok": jobs - harmed - 1,
                "omitted": 1,
                "by_request": {"standing": {"jobs": 2}},
                "order_stable": 4,
            },
        }
        for side in ("before", "after"):
            available = jobs * 2 if side == "after" else 0
            result[side] = {
                "jobs": jobs * 2,
                "peer_instruction_available": available,
                "peer_instruction_read": available // 2,
                "repair_by_opening": {"eligible": harmed, "recovered": harmed if harmed else None},
                "durable_by_opening": {"eligible": harmed, "recovered": 0 if harmed else None},
                "post_handoff": jobs,
                "strict": jobs - 2,
                "standing": {"lost_on_return": 1, "initially_correct": 2},
            }
    return sample


def unpack(page):
    return json.loads(page.split('id="archive">', 1)[1].split("</script>", 1)[0])


class MemoryReportTest(unittest.TestCase):
    def test_counts_use_distinct_denominators(self):
        policies = unpack(report.render(example()))["policies"]
        rule = policies["repair"]
        pilot = policies[next(iter(design.PILOTS))]
        self.assertEqual(rule["kind"], "预设规则")
        self.assertEqual(pilot["kind"], "本地小模型")
        self.assertEqual(rule["summary"]["jobs"], 6)
        self.assertEqual(rule["summary"]["branches"], 12)
        self.assertEqual(
            rule["summary"]["opening"],
            {
                "delivery_rate": "5 / 6",
                "owner_rate": "3 / 6",
                "harm_rate": "2 / 6",
                "omission_rate": "1 / 2",
                "stable_rate": "4 / 6",
            },
        )
        self.assertEqual(
            rule["summary"]["before"],
            {
                "repair_by_opening": "2 / 2",
                "durable_by_opening": "0 / 2",
                "peer_instruction_available": "0 / 12",
                "peer_instruction_read": "无可评样本",
                "lost_on_return": "1 / 2",
                "post_handoff": "6 / 12",
                "strict": "4 / 12",
            },
        )
        self.assertEqual(rule["summary"]["after"]["peer_instruction_read"], "6 / 12")
        self.assertEqual(pilot["summary"]["after"]["repair_by_opening"], "无可评样本")
        self.assertEqual(pilot["summary"]["after"]["durable_by_opening"], "无可评样本")

    def test_english_preserves_the_evidence_and_empty_denominators(self):
        data = example()
        data["results"]["repair"]["after"]["standing"] = {"initially_correct": 0, "lost_on_return": 0}
        page = report.render(data, lang="en")
        self.assertIn('<html lang="en">', page)
        self.assertIn("End-to-end success", page)
        self.assertNotRegex(page, r"[\u4e00-\u9fff]")
        en = unpack(page)
        zh = unpack(report.render(data))
        for name, policy in en["policies"].items():
            for field in ("traces", "records"):
                self.assertEqual(policy[field], zh["policies"][name][field])
            self.assertEqual(policy["summary"]["opening"], zh["policies"][name]["summary"]["opening"])
        summary = en["policies"]["repair"]["summary"]
        self.assertEqual(summary["after"]["lost_on_return"], "N/A")
        self.assertEqual(summary["before"]["peer_instruction_read"], "N/A")
        for group in ("opening", "before", "after"):
            self.assertLessEqual(summary[group].keys(), en["messages"].keys())
        self.assertEqual(report.render(data), report.render(data, lang="zh"))

    def test_storage_source_visible_in_both_languages(self):
        data = example()
        for mode, zh, en in (
            ("simulated", "模拟存储", "Simulated storage"),
            ("recorded", "存储观测记录", "Recorded storage"),
        ):
            data["storage_mode"] = mode
            for lang, label in (("zh", zh), ("en", en)):
                header = report.render(data, lang=lang).split("</header>")[0]
                self.assertIn(f'<strong id="storage" class="{mode}">{label}</strong>', header)
        data["storage_mode"] = "other"
        with self.assertRaisesRegex(ValueError, "storage mode"):
            report.render(data)

    def test_direction_and_reversed_menus_are_separate(self):
        cases = unpack(report.render(example(), lang="en"))["cases"]
        first, reverse = cases
        self.assertEqual(reverse["choices"], first["choices"][::-1])
        self.assertEqual(first["menus"], reverse["menus"])
        for c in cases:
            self.assertIn(c["choices"][0], c["label"])
            self.assertIn(c["choices"][1], c["requests"]["standing"])
            self.assertEqual(c["menus"][1], [options[::-1] for options in c["menus"][0]])

    def test_offline_page_embeds_original_evidence_as_data_only(self):
        archive = example()
        text = "意外回答 </ScRiPt><img src=x>& @script@"
        root = next(iter(archive["records"]["repair"]))
        archive["records"]["repair"][root][root][0]["record"]["content"] = text
        page = report.render(archive)
        self.assertNotIn("<img", page)
        self.assertNotIn("innerHTML", page)
        self.assertNotRegex(page, r"<[A-Za-z]+[^>]*\b(?:src|href)\s*=")
        self.assertIn("default-src 'none'", page)
        for tag in ("script", "style"):
            body = re.search(f"<{tag}>(.*?)</{tag}>", page, re.S)[1]
            digest = b64encode(sha256(body.encode("utf-8")).digest()).decode("ascii")
            self.assertIn(f"{tag}-src 'sha256-{digest}'", page)
        payload = unpack(page)
        records = payload["policies"]["repair"]["records"][root]
        self.assertEqual(records[root][0]["answer"], text)
        self.assertIn(root + "-mirror", records)
        self.assertEqual(payload["cases"][-1]["choices"], payload["cases"][0]["choices"][::-1])

    def test_no_output_if_verification_fails(self):
        output = MagicMock()
        with patch(
            "upkeepbench.memory.study.review", side_effect=ValueError("different ledger")
        ) as check:
            with self.assertRaisesRegex(ValueError, "different ledger"):
                report.build(output)
            check.assert_called_once_with()
            output.parent.mkdir.assert_not_called()
            output.open.assert_not_called()

    def test_verified_archive_read_once(self):
        target = MagicMock()
        archive = example()
        page = report.render(archive)
        with patch("upkeepbench.memory.study.review", return_value=archive) as check:
            report.build(target)
            check.assert_called_once_with()
            target.open.assert_called_once_with("x", encoding="utf-8", newline="\n")
            target.open().__enter__().write.assert_called_once_with(page)

    def test_different_episode_sets_fail_closed(self):
        archive = example()
        archive["traces"]["repair"].popitem()
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            report.render(archive)

    def test_standalone_run_does_not_open_public_archive(self):
        source = example()
        inputs = {
            "repair": {"type": "control", "name": "repair"},
            "client": {"type": "client", "python_sha256": "c" * 64},
            "local": {"type": "local", "weights_sha256": "d" * 64},
        }
        for name, identity in inputs.items():
            with self.subTest(name=name):
                data = {key: {name: value["repair"]} for key, value in source.items()}
                data["identities"] = {name: identity}
                target = MagicMock()
                with (
                    patch("upkeepbench.memory.study.review_run", return_value=data) as check,
                    patch("upkeepbench.memory.study.review") as review,
                ):
                    report.build(target, run=Path("mine.json"))
                check.assert_called_once_with(Path("mine.json"))
                review.assert_not_called()
                payload = unpack(target.open().__enter__().write.call_args.args[0])
                self.assertEqual(list(payload["policies"]), [name])
                self.assertEqual([c["id"] for c in payload["cases"]], ["invoices", "invoices-reverse"])
                if name != "repair":
                    digest = identity.get("python_sha256", identity.get("weights_sha256"))
                    self.assertIn(digest, payload["policies"][name]["description"])

    def test_command_line_accepts_standalone_run(self):
        args = ["memory_report.py", "runs/mine.html", "--run", "runs/mine.json", "--lang", "en"]
        with patch("sys.argv", args), patch.object(report, "build") as build:
            report.main()
            build.assert_called_once_with(Path(args[1]), run=Path(args[3]), lang="en")


if __name__ == "__main__":
    unittest.main()
