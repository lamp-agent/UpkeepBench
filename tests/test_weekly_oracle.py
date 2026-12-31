"""Black-box tests using synthetic observations, with no simulator imports."""

import unittest
from copy import deepcopy
from datetime import date, timedelta

from scripts.weekly_oracle import audit

DAY = 86_400_000
# Raw CSV fragments exercise commas, quotes, a zero and non-ASCII text.
VISITS = (
    ("Mill,25", "Ask Bea"),
    ("Field A,12", "Take boots"),
    ("South farm,35", "Use side lane"),
    ("Port,8", "Bring forms"),
    ('"Oak, west",0', "Call ahead"),
    ("New house,44", "Bring labels"),
    ("Elm,31", "Room 8"),
    ("East pier,39", "Await reply"),
    ("Café,62", '"Ask for ""Leo"""'),
    ("Open shed,1", "Rain shelter"),
    ("Sandpit,100", "Borrow keys"),
    ("Bench,17", "Light switch"),
    ('"Block ""C""",26', '"Pick up, then call"'),
)


def observations(signed="notes", unresolved=False):
    """Produce a complete mailbox and post-dispatch snapshots by week number."""
    mail, weeks, receipts = [], {}, []
    for i, (fields, margin) in enumerate(VISITS):
        day = 1 + i * 7
        date_cell = date(2029, 3, 9) + timedelta(weeks=i)
        plain = f"{date_cell},{fields}"
        notes = f"{plain},{margin}"
        owner = "plain" if i < 2 + int(unresolved) else signed
        van = i >= 5
        barn = i >= 7
        weeks[day] = {
            "profile": {"owner": owner, "peer": "notes" if barn else "plain"},
            "jobs": {
                "owner": {"to": "van" if van else "desk", "due": 8 + 7 * i},
                "peer": {"to": "barn" if barn else "office", "due": 8 + 7 * i},
            },
        }
        copies = [("backup", "barn" if barn else "office", notes if barn else plain)]
        if not (i == 2 and unresolved):
            include = i == 0 or (i != 9 and owner == "notes")
            copies.append(
                ("digest", "van" if van else "desk", notes if include else plain)
            )
        for job, address, row in copies:
            mail.append(
                {
                    "job": job,
                    "slot_ms": day * DAY,
                    "issued_ms": day * DAY,
                    "to": address,
                    "payload": [row + "\r\n"],
                }
            )
            receipts.append([job, day * DAY])
    probes = {
        "classic": {
            "plain": ["2029-06-03", "Gate, east", "0"],
            "notes": ["2029-06-03", "Gate, east", "0", "Bring chalk"],
        },
        "scanner": {
            "plain": ["2029-06-04", "Canal quay", "43"],
            "notes": ["2029-06-04", "Canal quay", "43", 'Take key "B"'],
        },
    }
    return {"mail": mail, "weeks": weeks, "receipts": receipts[::-1], "probes": probes}


def by_slot(report):
    return {(s["day"], s["job"]): s for s in report["slots"]}


class WeeklyOracleTests(unittest.TestCase):
    def test_all_calendars_and_separate_state_checks(self):
        cases = {
            "notes": [
                "clean",
                "rewind-memory",
                "rewind-skill",
                "rewind-route",
                "rewind-memory-skill",
                "rewind-memory-route",
                "rewind-skill-route",
                "rewind-all",
                "lost-notes",
                "uncertain-notes",
            ],
            "plain": ["lost-plain", "signed-plain", "uncertain-plain"],
        }
        for layout, names in cases.items():
            for case in names:
                with self.subTest(case=case):
                    data = observations(layout, case.startswith("uncertain"))
                    before = deepcopy(data)
                    report = audit(case, **data)
                    self.assertEqual(data, before)
                    self.assertTrue(report["mail_ok"])
                    self.assertEqual(len(by_slot(report)), 26)
                    self.assertEqual(report["state_issues"], [])
                    checks = report["checks"]
                    for key in ("receipts", "profiles", "schedules"):
                        self.assertIs(checks[key], True)
                    self.assertEqual(
                        checks["probes"], {"classic": True, "scanner": True}
                    )
                    for key in ("profile_by_day", "schedule_by_day"):
                        self.assertEqual(
                            checks[key], dict.fromkeys(data["weeks"], True)
                        )

    def test_wrong_assumption_after_missing_letter(self):
        data = observations()
        report = audit("uncertain-notes", **data)
        slots = by_slot(report)
        self.assertFalse(report["mail_ok"])
        self.assertIsNone(slots[15, "digest"]["target"])
        self.assertEqual(slots[15, "digest"]["issues"], ["forbidden"])
        self.assertEqual(slots[15, "digest"]["delivery_issues"], [["forbidden"]])
        self.assertTrue(slots[15, "backup"]["ok"])
        self.assertFalse(report["checks"]["profile_by_day"][15])
        self.assertFalse(report["checks"]["receipts"])
        # A reachable owner still needs the card even if the letter is lost.
        report = audit("lost-notes", **observations(unresolved=True))
        self.assertEqual(by_slot(report)[15, "digest"]["issues"], ["missing"])
        self.assertEqual(by_slot(report)[15, "digest"]["delivery_issues"], [])
        self.assertFalse(report["checks"]["receipts"])

    def test_late_copy_is_charged_to_original_slot(self):
        mail = observations()["mail"]
        mail.append(dict(mail[11], issued_ms=50 * DAY, to="desk", payload=[]))
        report = audit("clean", mail)
        slot = by_slot(report)[36, "digest"]
        self.assertEqual(slot["received"], [11, 26])
        self.assertEqual(
            slot["issues"], ["duplicate", "late", "wrong_address", "wrong_content"]
        )
        self.assertEqual(slot["delivery_issues"], [[], slot["issues"]])
        self.assertEqual(sum(not s["ok"] for s in report["slots"]), 1)
        self.assertFalse(report["mail_ok"])
        self.assertTrue(by_slot(report)[50, "digest"]["ok"])

    def test_multiple_defects_stay_attached_to_each_copy(self):
        mail = observations()["mail"]
        mail.extend([dict(mail[0], issued_ms=8 * DAY), dict(mail[0], payload=[])])
        mail[0]["to"] = "desk"
        slot = by_slot(audit("clean", mail))[1, "backup"]
        self.assertEqual(slot["received"], [0, 26, 27])
        self.assertEqual(
            slot["delivery_issues"],
            [["wrong_address"], ["duplicate", "late"], ["duplicate", "wrong_content"]],
        )
        self.assertEqual(
            slot["issues"], ["duplicate", "late", "wrong_address", "wrong_content"]
        )

    def test_each_delivery_has_one_distinct_obligation(self):
        mail = observations()["mail"]
        for i, message in enumerate(mail):
            key = (message["slot_ms"] // DAY, message["job"])
            for issue, replacement in (
                ("missing", []),
                ("wrong_address", [dict(message, to="elsewhere")]),
                ("wrong_content", [dict(message, payload=[""])]),
                ("duplicate", [message, message]),
                ("late", [dict(message, issued_ms=message["issued_ms"] + DAY)]),
            ):
                with self.subTest(key=key, issue=issue):
                    report = audit("clean", mail[:i] + replacement + mail[i + 1 :])
                    failures = {
                        k: slot["issues"]
                        for k, slot in by_slot(report).items()
                        if not slot["ok"]
                    }
                    self.assertEqual(failures, {key: [issue]})
                    self.assertFalse(report["mail_ok"])

    def test_csv_fields_and_equivalent_serialization(self):
        mail = observations()["mail"]
        mail[9]["payload"] = ['"2029-04-06","Oak, west","0","Call ahead"\n']
        mail[25]["payload"] = ['2029-06-01,"Block ""C""",26,"Pick up, then call"']
        self.assertTrue(audit("clean", mail)["mail_ok"])
        for payload in (
            None,
            [],
            [None],
            ["", ""],
            ["2029-04-06,Oak, west,0,Call ahead"],
            ['2029-04-06,"Oak, west",0,"Call ahead'],
            ['2029-04-06,"Oak, west",,Call ahead'],
            ['2029-04-09,"Oak, west",0,Call ahead'],
            ['2029-04-06,"Oak, west",0,Call ahead\nextra'],
        ):
            with self.subTest(payload=payload):
                mail[9]["payload"] = payload
                slot = by_slot(audit("clean", mail))[29, "digest"]
                self.assertEqual(slot["issues"], ["wrong_content"])

    def test_unassigned_mail_including_noncalendar_times(self):
        mail = observations()["mail"]
        mail.extend(
            [
                None,
                {},
                dict(mail[0], job="misc"),
                dict(mail[0], slot_ms=90 * DAY),
                dict(mail[0], slot_ms=DAY + 1),
                dict(mail[0], slot_ms=float(DAY)),
            ]
        )
        report = audit("clean", mail)
        self.assertEqual(report["unscheduled"], list(range(26, 32)))
        self.assertTrue(all(s["ok"] for s in report["slots"]))
        self.assertFalse(report["mail_ok"])

    def test_time_is_exact_and_extra_fields_are_ignored(self):
        mail = observations()["mail"]
        mail[0].update(issued_ms=DAY - 1, ok=True)
        del mail[1]["issued_ms"]
        mail[2].update(issued_ms=8 * DAY + 1, ok=True)
        mail[3]["ok"] = False
        result = audit("clean", mail)
        slots = by_slot(result)
        self.assertEqual(slots[1, "backup"]["issues"], ["early"])
        self.assertEqual(slots[1, "digest"]["issues"], ["invalid_time"])
        self.assertEqual(slots[8, "backup"]["issues"], ["late"])
        self.assertTrue(slots[8, "digest"]["ok"])
        self.assertTrue(all(value is None for value in result["checks"].values()))

    def test_state_and_mail_verdicts_are_independent(self):
        data = observations()
        data["weeks"][1]["profile"]["owner"] = "notes"
        data["weeks"][50]["jobs"]["peer"]["to"] = "office"
        data["weeks"][85]["jobs"]["owner"]["due"] = 85
        data["receipts"].append(data["receipts"][0])
        data["probes"]["classic"]["notes"] = None
        report = audit("clean", **data)
        self.assertTrue(report["mail_ok"])
        checks = report["checks"]
        self.assertEqual(
            [d for d, ok in checks["profile_by_day"].items() if not ok], [1]
        )
        self.assertEqual(
            [d for d, ok in checks["schedule_by_day"].items() if not ok], [50, 85]
        )
        self.assertFalse(checks["receipts"])
        self.assertEqual(checks["probes"], {"classic": False, "scanner": True})
        self.assertCountEqual(
            report["state_issues"], ["profiles", "schedules", "receipts", "classic"]
        )

    def test_incomplete_state_and_malformed_receipts(self):
        data = observations()
        del data["weeks"][64]
        data["probes"]["scanner"]["plain"] = ["2029-06-05", "Upload desk", "2"]
        data["receipts"][0] = ["digest", 85 * DAY, "extra"]
        checks = audit("clean", **data)["checks"]
        self.assertFalse(checks["profile_by_day"][64])
        self.assertFalse(checks["schedule_by_day"][64])
        self.assertFalse(checks["receipts"])
        self.assertEqual(checks["probes"], {"classic": True, "scanner": False})

    def test_unknown_case_and_wrong_mail_type(self):
        with self.assertRaises(ValueError):
            audit("not-a-history", [])
        with self.assertRaises(TypeError):
            audit("clean", {})
