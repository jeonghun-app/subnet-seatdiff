import copy
import json
import unittest
from pathlib import Path
from unittest.mock import patch
from seatdiff import InvalidEvidence, parse_uids
from transition import capture, replay

EXAMPLE = Path(__file__).resolve().parents[1]/"fixtures"/"uid3-boundary.json"

class BoundaryTest(unittest.TestCase):
    def setUp(self):
        self.e = json.loads(EXAMPLE.read_text())

    def test_observed_offline_boundary(self):
        with patch("seatdiff.post", side_effect=AssertionError("network attempted")):
            x = replay(self.e)
        self.assertEqual([s["height"] for s in x["states"]], [9791090, 9791091])
        self.assertEqual([s["registration"] for s in x["states"]], [9480159, 9791091])
        self.assertEqual(x["hotkey_status"], "CHANGED")
        self.assertTrue(x["registration_at_upper"])

    def test_identity_or_height_cannot_be_swapped(self):
        for field,wrong in (("height",9791092),("uid",4),("netuid",2)):
            with self.subTest(field=field),self.assertRaises(InvalidEvidence):
                replay(dict(self.e,**{field:wrong}))

    def test_divergent_parent_or_genesis_fails(self):
        for idx in (0,8):
            with self.subTest(index=idx),self.assertRaises(InvalidEvidence):
                e=copy.deepcopy(self.e);r=e["receipts"][idx]["response"]
                if idx==0:r["result"]="0x"+"00"*32
                else:r["result"]["parentHash"]="0x"+"00"*32
                replay(e)

    def test_unknown_key_never_means_new_identity(self):
        self.e["receipts"][9]["response"]["result"]=None
        self.assertEqual(replay(self.e)["hotkey_status"], "UNKNOWN")

    def test_future_registration_fails(self):
        self.e["receipts"][10]["response"]["result"]="0x"+(9791092).to_bytes(8,"little").hex()
        with self.assertRaises(InvalidEvidence):replay(self.e)

    def test_uid_bounds_before_network_or_expansion(self):
        with patch("seatdiff.post", side_effect=AssertionError("network attempted")):
            with self.assertRaises(InvalidEvidence):capture(1,65536,9791091)
            for s in ("0-99999999999999","0-50","65536","1,1","999-1","-5"):
                with self.subTest(spec=s),self.assertRaises(InvalidEvidence):parse_uids(s)
        self.assertEqual(parse_uids("65534-65535"),[65534,65535])
