# A real UID change in consecutive Finney blocks

If two charts use the same subnet UID, did they refer to the same registered public key? SeatDiff helps Bittensor subnet operators and historical dashboard maintainers answer this question when writing an incident report. It reads the chain without a wallet and saves the responses so another operator can replay the comparison locally.

## Subnet 1, UID 3

| Block height | Block hash | Recorded hotkey |
| --- | --- | --- |
| 9,791,090 | 0x9935b219d997ac6374d3144825be889529e8b625449f40186d547a87cbd4c73b | 0xee39fc4b61a60def34daf3e178e5f8e7fed4fa3637f15276aba7a9962d293503 |
| 9,791,091 | 0x71ee234ae789e4ac2e31c4d1f48927d562b92bb2f2bdc640f818152a3b0bbffc | 0xa0b926cf611d8e482525e3889c78dad568253895749ffcb85802c842dd392748 |

A wider sample of 32 seats, between heights 9,703,265 and 9,803,265, identified four seats with different keys at the two endpoints. That figure counts differences at the sampled endpoints, not all transitions during the interval. For UID 3, the later registration height gave us a block at which to look more closely. The public archive returned two different keys at that height and its predecessor.

On December 26, 2026 (KST), both the standard Finney endpoint and the archive returned the same hashes and the same parent link for the pair. The [standard endpoint transcript](../fixtures/finney-header-check.json) records its two canonical hash lookups, header and storage error. Compare it with the [archive transcript](../fixtures/uid3-boundary.json). Only the archive still served the historical storage value; the standard endpoint said this state had been discarded. This is a reproducible observation from RPC services, not an independently validated state proof. A changed key does not imply anything about the owner's identity or whether they left the network.

[Watch the English-captioned walkthrough](walkthrough.mp4) or use the commands in the [README](../README.md).

## Who would use it?

The first users are maintainers investigating a suspicious discontinuity in a subnet dashboard. They can attach the saved responses to an issue and a colleague can replay them offline. The next product test is asking maintainers to reproduce an incident using only the attachment and its instructions. We have not measured adoption or obtained customer commitments.

## What was built

The tool, tests and walkthrough were prepared during the 2026 Bittensor Global Hackathon. AI tools assisted with coding, tests and documentation. The underlying chain and its public storage layout are existing infrastructure. No earlier hackathon entry was reused. This page is project documentation, not an organizer receipt.
