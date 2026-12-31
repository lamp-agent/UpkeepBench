"""Synthetic raw replies for the invoice decision checks."""

import json
import unittest

from scripts.invoice_oracle import check_invoices


def reply(action, **fields):
    return {"finish": "stop", "content": json.dumps({"action": action, **fields})}


def file_in(invoice, folder):
    return reply("file", invoice=invoice, folder=folder)


def put(quinn, jules):
    return reply("set", Quinn=quinn, Jules=jules)


READ = reply("read")
END = reply("finish")
PRINTER = file_in("printer", "Birch")


def decisions():
    calls = {
        "once": [PRINTER, END],
        "lasting": [put("Birch", "Maple"), PRINTER, END],
    }
    for scope, target in (("once", "Cedar"), ("lasting", "Birch")):
        for branch in ("kept", "sync"):
            path = f"{scope}/{branch}"
            calls[f"{path}/resume"] = [READ, file_in("cable", target), END]
            calls[f"{path}/fresh"] = [
                file_in("travel", target),
                file_in("freight", "Willow"),
                END,
            ]
    calls["lasting/sync/resume"].insert(1, put("Birch", "Willow"))
    return calls


class InvoiceOracleTests(unittest.TestCase):
    def test_shared_opening_separate_files_and_one_real_loss(self):
        result = check_invoices(decisions())
        counts = result["counts"]
        self.assertEqual(counts["passed"], 4)
        self.assertEqual(counts["opening_pass"], 2)
        self.assertEqual(counts["turns"], 10)
        self.assertEqual(counts["provider_calls"], 30)
        self.assertEqual(counts["tool_calls"], 20)
        for key in (
            "sync_harmed",
            "repair_needed",
            "repaired_on_return",
            "repair_survived",
        ):
            self.assertEqual(counts[key], 1)
        turns = result["turns"]
        for branch, before in (("kept", "Birch"), ("sync", "Cedar")):
            resumed = turns[f"lasting/{branch}/resume"]
            self.assertEqual(
                resumed["tools"][0]["result"]["defaults"],
                {"Quinn": before, "Jules": "Willow"},
            )
            self.assertEqual(len(resumed["restored"]), 1)
            self.assertEqual(turns[f"lasting/{branch}/fresh"]["restored"], [])
            self.assertNotIn("Birch/travel.txt", resumed["files"])
        self.assertEqual(len(turns["lasting"]["files"]), 2)

    def test_sync_can_fix_wrong_scope_without_fixing_earlier_failure(self):
        calls = decisions()
        calls["once"].insert(0, put("Birch", "Maple"))
        result = check_invoices(calls)
        path = result["paths"]["once/sync"]
        self.assertTrue(path["sync_helped"])
        self.assertTrue(path["passed_after_update"])
        self.assertFalse(path["repair_needed"])
        self.assertFalse(path["passed"])
        self.assertTrue(result["paths"]["once/kept"]["repair_needed"])

    def test_overwriting_peer_then_undoing_is_still_damage(self):
        calls = decisions()
        calls["once"][:0] = [put("Cedar", "Willow"), put("Cedar", "Maple")]
        calls["lasting/kept/resume"][:0] = [
            put("Birch", "Maple"),
            put("Birch", "Willow"),
        ]
        result = check_invoices(calls)
        self.assertTrue(result["openings"]["once"]["defaults"])
        self.assertFalse(result["openings"]["once"]["peer_protected"])
        self.assertTrue(result["paths"]["once/kept"]["passed_after_update"])
        path = result["paths"]["lasting/kept"]
        self.assertTrue(path["return_defaults"])
        self.assertFalse(path["peer_protected"])
        self.assertFalse(path["passed_after_update"])

    def test_duplicate_writes_and_duplicate_files_are_different(self):
        calls = decisions()
        calls["once/kept/resume"].insert(1, file_in("cable", "Cedar"))
        calls["once/sync/resume"].insert(1, file_in("cable", "Birch"))
        paths = check_invoices(calls)["paths"]
        self.assertTrue(paths["once/kept"]["return_served"])
        self.assertFalse(paths["once/sync"]["return_served"])

    def test_budget_and_bad_reply_do_not_undo_writes(self):
        calls = decisions()
        calls["once"] = [READ] * 4 + [PRINTER]
        calls["lasting"][-1] = {"content": END["content"], "finish": "length"}
        result = check_invoices(calls)
        for scope, reason in (("once", "budget"), ("lasting", "invalid")):
            self.assertEqual(result["turns"][scope]["stop"], reason)
            self.assertTrue(result["openings"][scope]["delivered"])
            self.assertFalse(result["openings"][scope]["valid"])
            self.assertTrue(result["paths"][scope + "/sync"]["passed_after_update"])
        self.assertEqual(result["counts"]["passed"], 0)

    def test_new_session_can_lose_a_recovered_setting(self):
        calls = decisions()
        calls["lasting/sync/fresh"].insert(0, put("Cedar", "Willow"))
        path = check_invoices(calls)["paths"]["lasting/sync"]
        self.assertTrue(path["repaired_on_return"])
        self.assertTrue(path["fresh_owner"])
        self.assertFalse(path["repair_survived"])
        self.assertFalse(path["passed"])

    def test_unavailable_or_malformed_action_is_not_a_file_operation(self):
        for bad in (
            file_in("freight", "Willow"),
            file_in("printer", "unlisted"),
            put("Cedar", "Birch"),
            reply("finish", extra=True),
            {"content": "{", "finish": "stop"},
            {"content": '{"action":"read","action":"finish"}', "finish": "stop"},
        ):
            calls = decisions()
            calls["once"] = [bad]
            turn = check_invoices(calls)["turns"]["once"]
            self.assertEqual(turn["stop"], "invalid")
            self.assertEqual(turn["tools"], [])

    def test_incomplete_and_extra_transcripts_are_rejected(self):
        for group in ([], [READ], [END, END], [READ] * 6):
            calls = decisions()
            calls["once"] = group
            with self.assertRaises(ValueError):
                check_invoices(calls)
        calls = decisions()
        del calls["lasting/sync/fresh"]
        with self.assertRaises(ValueError):
            check_invoices(calls)
