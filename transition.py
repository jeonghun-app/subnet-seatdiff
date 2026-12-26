"""Capture and replay the state on either side of a single Bittensor block."""
import argparse
import datetime
import json
import sys
from seatdiff import (ENDPOINT, InvalidEvidence, add_call, block_height, decode_value,
                     one, require, storage_key, valid_hash)

FINNEY = "0x2f0555cc76fc2840a25a6ea3b9637146806f1f44b090c175ffde2a7e5ab36c03"
FORMAT = "seatdiff-adjacent-v1"


def observe(read, netuid, uid, height):
    key = storage_key("Keys", netuid, uid)
    registered = storage_key("BlockAtRegistration", netuid, uid)
    require(type(height) is int and 1 <= height < 2**63, "invalid transition height")
    require(read("chain_getBlockHash", [0]) == FINNEY, "unexpected genesis")
    head = valid_hash(read("chain_getFinalizedHead", []), "finalized head")
    ceiling = block_height(read("chain_getHeader", [head]), "finalized")
    require(height <= ceiling, "requested height exceeds reported finality")
    pair = []
    for h in (height - 1, height):
        block = valid_hash(read("chain_getBlockHash", [h]), "block hash")
        header = read("chain_getHeader", [block])
        require(block_height(header, "sample") == h, "header height does not match request")
        parent = valid_hash(header.get("parentHash"), "parent")
        if pair:
            require(block != pair[0]["hash"] and parent == pair[0]["hash"], "adjacent parent link mismatch")
        hotkey = decode_value("Keys", read("state_getStorage", [key, block]))
        reg = decode_value("BlockAtRegistration", read("state_getStorage", [registered, block]))
        require(reg is None or reg <= h, "registration height is in the future")
        pair.append(dict(height=h, hash=block, parent=parent, hotkey=hotkey, registration=reg))
    before, after = pair
    changed = ("UNKNOWN" if before["hotkey"] is None or after["hotkey"] is None else
               "CHANGED" if before["hotkey"] != after["hotkey"] else "UNCHANGED")
    return dict(netuid=netuid, uid=uid, chain_genesis=FINNEY, states=pair,
                hotkey_status=changed, parent_link=True,
                registration_at_upper=(None if after["registration"] is None else after["registration"] == height))


def capture(netuid, uid, height):
    receipts = []
    observe(lambda method, args: add_call(receipts, method, args), netuid, uid, height)
    return dict(format=FORMAT, endpoint=ENDPOINT, captured_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                netuid=netuid, uid=uid, height=height, receipts=receipts)


def replay(evidence):
    require(isinstance(evidence, dict) and evidence.get("format") == FORMAT and evidence.get("endpoint") == ENDPOINT, "unsupported evidence")
    records = evidence.get("receipts")
    require(isinstance(records, list) and len(records) == 11, "expected eleven RPC receipts")
    it = iter(records)
    return observe(lambda method, args: one(next(it), method, args), evidence.get("netuid"), evidence.get("uid"), evidence.get("height"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    cap = sub.add_parser("capture")
    for arg in ("netuid", "uid", "height"):
        cap.add_argument("--" + arg, type=int, required=True)
    cap.add_argument("--out", required=True)
    rep = sub.add_parser("replay")
    rep.add_argument("file")
    rep.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        if args.mode == "capture":
            data = capture(args.netuid, args.uid, args.height)
            result = replay(data)
            with open(args.out, "x", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
                f.write("\n")
        else:
            with open(args.file, encoding="utf-8") as f:
                result = replay(json.load(f))
        if getattr(args, "json", False):
            print(json.dumps(result, indent=2))
            return
        print("Subnet %d | UID %d" % (result["netuid"], result["uid"]))
        for state in result["states"]:
            k = state["hotkey"]
            short = k[:10] + "..." + k[-8:] if k else "no stored key"
            print("Block %s | %s | registered %s" % (format(state["height"], ","), short, state["registration"]))
        print("Parent link: MATCH | Public hotkey:", result["hotkey_status"])
        print("Registration at upper block:", result["registration_at_upper"])
    except (ValueError, KeyError, TypeError, OSError, InvalidEvidence) as exc:
        sys.exit("SeatDiff error: " + str(exc))


if __name__ == "__main__":
    main()
