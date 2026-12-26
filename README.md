# Subnet SeatDiff

[Watch the walkthrough](docs/walkthrough.mp4) · [Read the incident and pitch](docs/case.md)

Reproduce a hotkey change at two **consecutive** Bittensor blocks with Python 3.9 or later, without a network connection:

```sh
python3 transition.py replay fixtures/uid3-boundary.json
```

Subnet 1, UID 3 changed registered keys from block 9,791,090 to 9,791,091. The replay checks the genesis, both block heights, their parent link, the exact storage requests and the later registration height. Re-fetch the archived states with `python3 transition.py capture --netuid 1 --uid 3 --height 9791091 --out my-boundary.json`. Each capture uses a single public archive node; saved responses are not self-authenticating. Both tools are read-only, use no wallet, and have no Python package dependencies.

Compare a selected subnet's numeric UID slots at two finalized Bittensor blocks. The tool reads raw `Keys` storage, reports the public AccountId32 bytes, and optionally shows `BlockAtRegistration`. A changed slot key means only that the value at that UID differs between snapshots. It does **not** prove that the previous hotkey exited the subnet or explain the transition.

## Optional: find candidate seats offline

```sh
python3 seatdiff.py replay fixtures/live.json
python3 seatdiff.py replay fixtures/live.json --json > result.json
python3 -m unittest discover -s tests -v
```

This wider comparison helps find candidates for the consecutive-block tool above; it does not localize a change on its own. The included live receipt capture covers subnet 1, UIDs 0–31, at two finalized blocks 100,000 heights apart. It was recorded from `https://archive.chain.opentensor.ai` on 2026-12-26. The replay checks the exact RPC requests and responses without network access. Run it yourself to see the exact heights, hashes, keys, and counts. Tests synthesize mutations of the live receipt in memory; those mutations are not presented as live captures.

## New read-only capture

```sh
python3 seatdiff.py capture --netuid 1 --uids 0-31 --gap 100000 --with-registration --out my-capture.json
python3 seatdiff.py replay my-capture.json
```

`--uids` accepts an inclusive range or comma list, with 1–50 unique UIDs per capture. The 50 UID limit respects the archive endpoint's observed JSON-RPC batch limit of 50 requests. Capture uses only `chain_getFinalizedHead`, `chain_getHeader`, `chain_getBlockHash`, and `state_getStorage`. It writes locally; it does not sign, transact, register, scan subnets, or change accounts.

## Evidence and interpretation

- `fixtures/live.json` contains request and response JSON for the finalized head, headers, historical block hash, two genesis reads, and each storage batch. Replay requires a single subnet and the same explicit UID list in both snapshots, matching request keys, complete unique response IDs, equal genesis values, valid headers, and strictly increasing heights.
- `Keys` is decoded as exactly 32 raw bytes (`0x` plus 64 hex digits). These are public AccountId32 bytes, not SS58 strings. `BlockAtRegistration` is decoded as little endian `u64` when requested. A null storage value is `unknown_missing_storage`. It is never treated as an occupied UID or an empty account. A missing RPC response, error, malformed value, or failed invariant aborts replay.
- The storage path is `Twox128("SubtensorModule") + Twox128(item) + SCALE u16 netuid + SCALE u16 uid`. `Keys` and `BlockAtRegistration` are `Identity`/`Identity` double maps in the pinned upstream source: [Keys line 3550](https://github.com/RaoFoundation/subtensor/blob/2e576278b0119f3d7dd2596228895d2b04681122/pallets/subtensor/src/lib.rs#L3550), [BlockAtRegistration line 3638](https://github.com/RaoFoundation/subtensor/blob/2e576278b0119f3d7dd2596228895d2b04681122/pallets/subtensor/src/lib.rs#L3638). The two Twox prefixes are embedded constants, independently calculated using system `libxxhash.so.0` on the capture host and the Keys prefix verified with a live UID 0 lookup. Replay makes no runtime metadata query; if the pallet name, value type, or hashers change in a runtime upgrade, the capture/decoder must be reviewed.
- A block gap is a height interval, not a time interval. Two samples cannot reveal intermediate UID changes or the reason for a change. The archive RPC responses are retained as audit evidence but are not cryptographic state proofs. Offline replay validates internal consistency, not chain authenticity or trust in the endpoint. A shared endpoint and two equal genesis reads are the chain identity check available in this prototype.

## Dependencies

Python 3.9+ standard library only. No Python packages, credentials, node connection, or network access are needed for replay. Live capture needs HTTPS access to the official archive endpoint. The upstream subtensor code is linked for reference and is not bundled.
