# RIGHTRAIL V3 milestone — closing the V2 gaps

Date: 2026-12-07. Baseline: RIGHTRAIL v2 (Portal Project 480 pts; V2 milestone
300 pts). V3 adds `ScopedRightsGateV3` anchored to the unchanged RightsRail
AI-permit contract. V1/V2 contracts and the production workspace are untouched.

## Why this delta

The V2 README named its own weaknesses. V3 closes exactly those:

1. **One-time delivery depended on Redis claim retention** → `claim_delivery`
   makes the chain the atomic claim store. First claim wins; a second claim
   for the same receipt is rejected on-chain (execution ERROR, finalized).
   No off-chain retention assumption remains on the claim path.
2. **Separate-asset isolation unverified** → two live assets (#7 Alpha,
   #8 Beta); asset-B receipts fail verification under asset-A challenges and
   claim independently.
3. **Live negative tests missing** → quota race for the last unit, duplicate
   challenge, DENY issuance rejection, expired+revoked simultaneously, and
   simultaneous grants under selective revocation — each with finalized txs.
4. **README lacked direct tx hashes** → `docs/ONCHAIN_EVIDENCE_V3.md` lists
   every transaction; the README V3 section carries the gate + deploy tx.

Plus two lifecycle upgrades: `expire_grant` (permissionless terminal expiry
finalization) and the `grant_status` / `verify_receipt` views; the clock moves
from wall time to transaction time (validator-deterministic).

## Before → after

| Metric | V2 | V3 |
|---|---|---|
| Gate contract | `0xfaf2E736…23Df3` (9 methods) | `0xa837De2e…85f73` (15 methods) |
| Gate test suite | 7 tests | 23 tests (7 preserved behaviors + 16 new) |
| Repo test total | ~41 | ~57 |
| Delivery claim | Redis SET NX (off-chain assumption) | on-chain `claim_delivery`, double-claim rejected |
| Assets with live grants | 1 synthetic asset | 2 assets, isolation proven |
| Live negatives | listed as remaining | quota race, dup challenge, DENY issue, expired+revoked — all finalized |
| Expiry | clock check at read | + terminal `expire_grant` finalization |
| Invariants | 12 | 12 preserved + 7 new (`docs/INVARIANTS-V2-V3.md`) |

## Live result summary

5 grants, 4 receipts, 2 on-chain claims, 1 finalized expiry. Final states:
grant #1 REVOKED, #2 EXHAUSTED, #3 EXHAUSTED (asset 8), #4 EXPIRED
(finalized), #5 REVOKED with 0 seconds remaining (revoked and expired).
AI adjudications: 5 PERMIT (educational, attributed) and 1 DENY (commercial
resale, no credit) — the DENY could not mint a grant. Full tx table:
`docs/ONCHAIN_EVIDENCE_V3.md`.

## Remaining / not claimed

- The V2 production backend still uses Redis for HTTP delivery; V3 removes the
  retention assumption from the claim decision, but wiring the production
  API to `claim_delivery` is a follow-up integration step.
- Cross-wallet live paths reuse V2 production evidence (distinct requesters);
  the V3 demo wallet is owner+requester, with wrong-actor paths unit-tested.
- Testnet only; creator assertions, not legal ownership; no DRM claim.
