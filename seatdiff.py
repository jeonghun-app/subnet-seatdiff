#!/usr/bin/env python3
"""Compare raw public Keys storage for selected subnet UIDs at two finalized blocks."""
import argparse
import copy
import datetime
import json
import re
import sys
import urllib.request

ENDPOINT = "https://archive.chain.opentensor.ai"
# Substrate Twox128("SubtensorModule") + Twox128(item), verified against live storage.
PREFIXES = {
    "Keys": "0x658faa385070e074c85bf6b568cf05559f99a2ce711f3a31b2fc05604c93f179",
    "BlockAtRegistration": "0x658faa385070e074c85bf6b568cf05555306000b65aa58c97bf98ad9f8619049",
}
HASH = re.compile(r"0x[0-9a-f]{64}\Z")

class InvalidEvidence(ValueError):
    pass

def require(ok, reason):
    if not ok:
        raise InvalidEvidence(reason)

def storage_key(item, netuid, uid):
    require(item in PREFIXES, "unknown storage item")
    require(type(netuid) is int and 0 <= netuid <= 65535, "invalid netuid")
    require(type(uid) is int and 0 <= uid <= 65535, "invalid uid")
    return PREFIXES[item] + netuid.to_bytes(2, "little").hex() + uid.to_bytes(2, "little").hex()

def request(method, params, ident=1):
    return {"jsonrpc": "2.0", "id": ident, "method": method, "params": params}

def post(payload):
    data = json.dumps(payload, separators=(",", ":")).encode()
    req = urllib.request.Request(ENDPOINT, data=data, headers={"Content-Type": "application/json", "User-Agent": "Subnet-SeatDiff/1"})
    with urllib.request.urlopen(req, timeout=90) as res:
        return json.load(res)

def add_call(receipts, method, params):
    req = request(method, params)
    res = post(req)
    receipts.append({"request": req, "response": res})
    require(isinstance(res, dict) and res.get("id") == 1 and "result" in res and "error" not in res, method + " RPC failed")
    return res["result"]

def capture(netuid, uids, gap, with_registration):
    require(type(netuid) is int and 0 <= netuid <= 65535 and all(type(x) is int and 0 <= x <= 65535 for x in uids), 'invalid subnet or UID')
    require(gap > 0, "gap must be positive")
    require(uids and len(uids) == len(set(uids)) and len(uids) <= 50, "capture supports 1-50 unique UIDs")
    receipts = []
    newest = add_call(receipts, "chain_getFinalizedHead", [])
    require(isinstance(newest, str) and HASH.fullmatch(newest), "invalid finalized head")
    header = add_call(receipts, "chain_getHeader", [newest])
    require(isinstance(header, dict) and isinstance(header.get("number"), str), "missing latest header")
    latest_height = int(header["number"], 16)
    require(latest_height > gap, "gap exceeds chain height")
    older_height = latest_height - gap
    older = add_call(receipts, "chain_getBlockHash", [older_height])
    require(isinstance(older, str) and HASH.fullmatch(older), "old block unavailable")
    add_call(receipts, "chain_getHeader", [older])
    add_call(receipts, "chain_getBlockHash", [0])
    items = ["Keys"] + (["BlockAtRegistration"] if with_registration else [])
    for block in (older, newest):
        for item in items:
            reqs = [request("state_getStorage", [storage_key(item, netuid, uid), block], ident)
                    for ident, uid in enumerate(uids)]
            for start in range(0, len(reqs), 50):
                chunk = reqs[start:start + 50]
                res = post(chunk)
                receipts.append({"request": chunk, "response": res})
    add_call(receipts, "chain_getBlockHash", [0])
    evidence = {
        "format": "subnet-seatdiff-receipts-v1",
        "origin": "live-archive-rpc-capture",
        "endpoint": ENDPOINT,
        "captured_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "netuid": netuid,
        "uids": uids,
        "include_registration": with_registration,
        "receipts": receipts,
    }
    replay(evidence)
    return evidence

def one(receipt, method, params):
    require(isinstance(receipt, dict) and receipt.get("request") == request(method, params), "unexpected RPC request: " + method)
    response = receipt.get("response")
    require(isinstance(response, dict) and response.get("jsonrpc") == "2.0" and response.get("id") == 1 and "error" not in response and "result" in response, "invalid RPC response: " + method)
    return response["result"]

def valid_hash(value, label):
    require(isinstance(value, str) and HASH.fullmatch(value) is not None, "invalid " + label)
    return value

def block_height(header, label):
    require(isinstance(header, dict) and isinstance(header.get("number"), str) and re.fullmatch(r"0x[0-9a-f]+", header["number"]), "invalid " + label + " header")
    return int(header["number"], 16)

def decode_value(item, raw):
    if raw is None:
        return None
    require(isinstance(raw, str) and raw.startswith("0x") and re.fullmatch(r"0x[0-9a-f]*", raw), "invalid " + item + " hex")
    data = bytes.fromhex(raw[2:])
    if item == "Keys":
        require(len(data) == 32, "Keys value is not raw AccountId32")
        return raw
    require(len(data) == 8, "BlockAtRegistration value is not u64")
    return int.from_bytes(data, "little")

def batch_values(receipt, block, netuid, uids, items):
    expected = [request("state_getStorage", [storage_key(item, netuid, uid), block], ident)
                for ident, (item, uid) in enumerate((item, uid) for item in items for uid in uids)]
    require(isinstance(receipt, dict) and receipt.get("request") == expected, "storage request coverage mismatch")
    responses = receipt.get("response")
    if isinstance(responses, dict) and len(expected) == 1:
        responses = [responses]
    require(isinstance(responses, list) and len(responses) == len(expected), "storage response coverage mismatch")
    by_id = {}
    for response in responses:
        require(isinstance(response, dict) and response.get("jsonrpc") == "2.0" and type(response.get("id")) is int and "result" in response and "error" not in response, "invalid storage response")
        ident = response["id"]
        require(0 <= ident < len(expected) and ident not in by_id, "duplicate or unexpected storage response ID")
        by_id[ident] = response["result"]
    require(len(by_id) == len(expected), "missing storage response")
    return {(item, uid): decode_value(item, by_id[ident])
            for ident, (item, uid) in enumerate((item, uid) for item in items for uid in uids)}

def replay(evidence):
    require(isinstance(evidence, dict) and evidence.get("format") == "subnet-seatdiff-receipts-v1", "unsupported evidence format")
    require(evidence.get("origin") == "live-archive-rpc-capture" and evidence.get("endpoint") == ENDPOINT, "evidence is not labeled as an archive capture")
    netuid, uids = evidence.get("netuid"), evidence.get("uids")
    require(type(netuid) is int and 0 <= netuid <= 65535, "invalid netuid")
    require(isinstance(uids, list) and 0 < len(uids) <= 50 and all(type(uid) is int and 0 <= uid <= 65535 for uid in uids) and len(uids) == len(set(uids)), "invalid UID coverage")
    with_registration = evidence.get("include_registration")
    require(type(with_registration) is bool, "invalid registration option")
    receipts = evidence.get("receipts")
    require(isinstance(receipts, list) and len(receipts) == 6 + 2 * (1 + int(evidence.get("include_registration") is True)), "incomplete receipt set")
    newest = valid_hash(one(receipts[0], "chain_getFinalizedHead", []), "finalized head")
    new_height = block_height(one(receipts[1], "chain_getHeader", [newest]), "latest")
    old_receipt = receipts[2]
    require(isinstance(old_receipt, dict) and isinstance(old_receipt.get("request"), dict), "missing historical hash request")
    args = old_receipt["request"].get("params")
    require(isinstance(args, list) and len(args) == 1 and type(args[0]) is int, "invalid old height request")
    old_height = args[0]
    require(0 <= old_height < new_height, "block heights must increase")
    older = valid_hash(one(old_receipt, "chain_getBlockHash", [old_height]), "old block hash")
    require(older != newest, "same block in both snapshots")
    require(block_height(one(receipts[3], "chain_getHeader", [older]), "old") == old_height, "old height/hash mismatch")
    genesis = valid_hash(one(receipts[4], "chain_getBlockHash", [0]), "genesis")
    require(valid_hash(one(receipts[-1], "chain_getBlockHash", [0]), "second genesis") == genesis, "genesis mismatch")
    items = ["Keys"] + (["BlockAtRegistration"] if with_registration else [])
    old_values = {}
    new_values = {}
    for index, item in enumerate(items):
        old_values.update(batch_values(receipts[5 + index], older, netuid, uids, [item]))
        new_values.update(batch_values(receipts[5 + len(items) + index], newest, netuid, uids, [item]))
    rows = []
    for uid in uids:
        before, after = old_values["Keys", uid], new_values["Keys", uid]
        status = "unknown_missing_storage" if before is None or after is None else ("unchanged" if before == after else "changed")
        row = {"uid": uid, "status": status, "old_key": before, "new_key": after}
        if with_registration:
            row["old_block_at_registration"] = old_values["BlockAtRegistration", uid]
            row["new_block_at_registration"] = new_values["BlockAtRegistration", uid]
        rows.append(row)
    return {"format": "subnet-seatdiff-result-v1", "origin": evidence["origin"], "endpoint": ENDPOINT,
            "genesis": genesis, "netuid": netuid,
            "old": {"height": old_height, "hash": older}, "new": {"height": new_height, "hash": newest},
            "rows": rows,
            "counts": {label: sum(row["status"] == label for row in rows) for label in ("changed", "unchanged", "unknown_missing_storage")},
            "note": "UID slot comparison only; a changed key does not establish whether an identity exited the subnet."}

def parse_uids(spec):
    if re.fullmatch(r"[0-9]+-[0-9]+", spec):
        start, end = (int(x) for x in spec.split("-"))
        require(0 <= start <= end <= 65535 and end - start < 50, "range must select 1-50 valid UIDs")
        return list(range(start, end + 1))
    parts = spec.split(",")
    require(1 <= len(parts) <= 50 and all(re.fullmatch(r"[0-9]{1,5}", p) for p in parts), "select 1-50 valid UIDs")
    uids = [int(x) for x in parts]
    require(max(uids) <= 65535 and len(set(uids)) == len(uids), "invalid or duplicate UID")
    return uids

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    cap = commands.add_parser("capture", help="capture finalized live JSON-RPC receipts")
    cap.add_argument("--netuid", type=int, required=True)
    cap.add_argument("--uids", required=True, help="comma list or inclusive range, e.g. 0-31")
    cap.add_argument("--gap", type=int, default=100000, help="historical block offset from finalized head")
    cap.add_argument("--with-registration", action="store_true")
    cap.add_argument("--out", required=True)
    rep = commands.add_parser("replay", help="offline validate and compare captured receipts")
    rep.add_argument("evidence")
    rep.add_argument("--json", action="store_true", help="machine-readable result")
    args = parser.parse_args()
    try:
        if args.command == "capture":
            uids = parse_uids(args.uids)
            evidence = capture(args.netuid, uids, args.gap, args.with_registration)
            with open(args.out, "x", encoding="utf-8") as f:
                json.dump(evidence, f, indent=2)
                f.write("\n")
            print("Captured", args.out)
            result = replay(evidence)
        else:
            with open(args.evidence, encoding="utf-8") as f:
                result = replay(json.load(f))
        if getattr(args, "json", False):
            print(json.dumps(result, indent=2))
        else:
            print("Subnet", result["netuid"], "genesis", result["genesis"])
            print("Finalized blocks", result["old"]["height"], "->", result["new"]["height"])
            print("Counts:", result["counts"])
            for row in result["rows"]:
                print("UID", row["uid"], row["status"], row["old_key"], "->", row["new_key"])
            print(result["note"])
    except (InvalidEvidence, ValueError, OSError, KeyError, urllib.error.URLError) as exc:
        parser.exit(2, "SeatDiff error: " + str(exc) + "\n")

if __name__ == "__main__":
    main()
