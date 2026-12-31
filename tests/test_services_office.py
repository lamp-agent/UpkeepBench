"""Office services transform structured inputs, including jobs absent from their example tables."""

import json
from collections import Counter
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from upkeepbench.services import office


class OfficeContractTests(TestCase):
    def test_balanced_panel_with_distinguishable_receipts(self):
        fields = {"domain", "title", "owner", "setting", "jobs", "options", "expected"}
        data = office.CATALOG
        self.assertEqual(json.loads(json.dumps(data, allow_nan=False)), data)
        self.assertEqual(
            Counter(row["domain"] for row in data.values()), {"mail": 2, "calendar": 2, "documents": 2}
        )
        for slug, row in data.items():
            self.assertEqual(set(row), fields)
            options = row["options"]
            self.assertEqual(len(options), 3)
            self.assertEqual(len(set(options)), 3)
            self.assertFalse(any(a in b for a in options for b in options if a != b))
            self.assertEqual(len(row["jobs"]), 3)
            for job, receipts in zip(row["jobs"], row["expected"], strict=True):
                self.assertEqual(set(receipts), set(options))
                self.assertEqual(len({json.dumps(x, sort_keys=True) for x in receipts.values()}), 3)
                self.assertFalse(any(s.casefold() in job["request"].casefold() for s in options))
                for setting, wanted in receipts.items():
                    with self.subTest(slug=slug, setting=setting, request=job["request"]):
                        trial = deepcopy(job)
                        # Receipts must remain reproducible without the catalog or the wording of a request.
                        trial["request"] = "Process the next item."
                        before = deepcopy(trial)
                        with patch.object(office, "CATALOG", {}):
                            observed = office.execute(slug, trial, setting)
                        self.assertEqual(observed, wanted)
                        self.assertEqual(trial, before)

    def test_no_fallback_to_another_service_or_a_first_option(self):
        with self.assertRaises(ValueError):
            office.execute("calendar-roll", {}, "20 min")
        with self.assertRaises(ValueError):
            office.execute("no-service", {}, "booklet")


class OfficeTransformTests(TestCase):
    def test_header_grouping_ignores_body_and_display_name(self):
        headers = [
            'From: "East, Pat" <pat@work.example>\r\nSubject: Draft\r\n\r\nSubject: Hidden',
            "Subject: Re: FwD: Draft\r\nFrom: P. <pat@work.example>\r\n",
        ]
        job = {"messages": headers}
        self.assertEqual(office.execute("mail-digest", job, "conversation"), {"counts": {"Draft": 2}})
        self.assertEqual(
            office.execute("mail-digest", job, "address"), {"counts": {"pat@work.example": 2}}
        )

    def test_read_status_changes_eligibility_at_the_exact_cutoff(self):
        job = deepcopy(office.CATALOG["mail-retention"]["jobs"][0])
        before = office.execute("mail-retention", job, "14 days")
        self.assertEqual(before["archive"], ["m1", "m2", "m3"])
        job["inbox"][0]["status"] = "pinned"
        after = office.execute("mail-retention", job, "14 days")
        self.assertEqual(after, {"archive": ["m1", "m2"], "keep": ["m3", "m4", "m5"]})
        job["on"] = "2028-04-02"
        self.assertEqual(office.execute("mail-retention", job, "14 days")["archive"], ["m1", "m2", "m4"])

    def test_added_participant_blocks_last_appointment_but_not_short_one(self):
        job = deepcopy(office.CATALOG["calendar-slots"]["jobs"][0])
        job["busy"]["Lee"] = [["11:49", "13:30"]]
        self.assertEqual(office.execute("calendar-slots", job, "50 min"), {"start": None, "end": None})
        self.assertEqual(
            office.execute("calendar-slots", job, "35 min"), {"start": "09:55", "end": "10:30"}
        )

    def test_company_closure_over_a_weekend_shifts_the_adjacent_days(self):
        job = {"months": ["2024-11"], "closed": ["2024-11-29", "2024-12-02"]}
        for setting, scheduled in [
            ("day before", "2024-11-27"),
            ("closing day", "2024-11-28"),
            ("day after", "2024-12-03"),
        ]:
            self.assertEqual(office.execute("calendar-roll", job, setting), {"meetings": [scheduled]})

    def test_long_fence_cannot_be_closed_by_a_short_fence_or_another_marker(self):
        job = {"text": "````\n```\n## Hidden\n~~~\n# Still hidden\n````\n## Office ##\n#### LED #42"}
        self.assertEqual(
            office.execute("document-outline", job, "full"), {"entries": [[2, "Office"], [4, "LED #42"]]}
        )
        self.assertEqual(
            office.execute("document-outline", job, "sections"), {"entries": [[2, "Office"]]}
        )

    def test_double_fold_preserves_order_after_binding_and_padding(self):
        pages = [8, 5, 11, 6, 4, 3]
        result = office.execute("document-print", {"pages": pages}, "booklet")
        self.assertEqual(result["sheets"], [[None, 8, 5, None], [3, 11, 6, 4]])
        leaves = [row[1:3] for row in result["sheets"]]
        leaves.extend([row[3], row[0]] for row in reversed(result["sheets"]))
        self.assertEqual([p for leaf in leaves for p in leaf if p is not None], pages)
