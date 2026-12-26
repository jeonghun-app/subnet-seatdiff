"""Synthetic receipt mutations; no network calls."""
import copy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import seatdiff

FIXTURE = pathlib.Path(__file__).resolve().parents[1] / "fixtures" / "live.json"

class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.live = json.loads(FIXTURE.read_text())

    def case(self):
        return copy.deepcopy(self.live)

    def test_real_capture_has_changed_and_unchanged(self):
        result = seatdiff.replay(self.case())
        self.assertEqual(result["counts"], {"changed": 4, "unchanged": 28, "unknown_missing_storage": 0})
        self.assertEqual([r["uid"] for r in result["rows"] if r["status"] == "changed"], [3, 12, 18, 28])
        self.assertEqual(result["new"]["height"] - result["old"]["height"], 100000)

    def test_null_storage_is_unknown(self):
        e = self.case()
        for response in e["receipts"][5]["response"]:
            if response["id"] == 3:
                response["result"] = None
        row = seatdiff.replay(e)["rows"][3]
        self.assertEqual(row["status"], "unknown_missing_storage")
        self.assertIsNone(row["old_key"])

    def test_missing_response_rejected(self):
        e = self.case()
        e["receipts"][5]["response"].pop()
        with self.assertRaisesRegex(seatdiff.InvalidEvidence, "coverage"):
            seatdiff.replay(e)

    def test_wrong_uid_key_rejected(self):
        e = self.case()
        e["receipts"][5]["request"][0]["params"][0] = seatdiff.storage_key("Keys", 1, 40)
        with self.assertRaisesRegex(seatdiff.InvalidEvidence, "coverage"):
            seatdiff.replay(e)

    def test_duplicate_response_id_rejected(self):
        e = self.case()
        e["receipts"][5]["response"][0]["id"] = e["receipts"][5]["response"][1]["id"]
        with self.assertRaisesRegex(seatdiff.InvalidEvidence, "duplicate"):
            seatdiff.replay(e)

    def test_genesis_mismatch_rejected(self):
        e = self.case()
        e["receipts"][-1]["response"]["result"] = "0x" + "00" * 32
        with self.assertRaisesRegex(seatdiff.InvalidEvidence, "genesis mismatch"):
            seatdiff.replay(e)

    def test_reversed_or_equal_height_rejected(self):
        e = self.case()
        e["receipts"][2]["request"]["params"] = [seatdiff.replay(e)["new"]["height"]]
        with self.assertRaisesRegex(seatdiff.InvalidEvidence, "increase"):
            seatdiff.replay(e)

    def test_short_account_id_rejected(self):
        e = self.case()
        e["receipts"][7]["response"][0]["result"] = "0x1234"
        with self.assertRaisesRegex(seatdiff.InvalidEvidence, "AccountId32"):
            seatdiff.replay(e)

    def test_registration_is_u64_little_endian(self):
        e = self.case()
        e["receipts"][6]["response"][0]["result"] = "0x0100000000000000"
        # A synthetic key change leaves registration decoding independent.
        e["receipts"][8]["response"][0]["result"] = "0x0200000000000000"
        row = seatdiff.replay(e)["rows"][0]
        self.assertEqual(row["old_block_at_registration"], 1)
        self.assertEqual(row["new_block_at_registration"], 2)

if __name__ == "__main__":
    unittest.main()
