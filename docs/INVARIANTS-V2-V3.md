# RIGHTRAIL invariants — V2 → V3 comparison

V3 (`contracts/scoped_rights_gate_v3.py`) is a new gate anchored to the same
RightsRail AI-permit contract (`0xef37288aB08A30697841C4fFe93C1D71E23C464b`).
The V2 gate (`0xfaf2E73666CBBa767790c0Dc84BB838446b23Df3`) is untouched.
Every V2 invariant is preserved; V3 adds three and changes one implementation
detail (clock source). Test names refer to `tests/test_scoped_rights_gate_v3.py`
unless marked V2 (`tests/test_scoped_rights_gate.py`).

## Preserved V2 invariants

| # | Invariant | V2 mechanism | V3 status | Proving test |
|---|---|---|---|---|
| 1 | Grants issue only against a live AI PERMIT | `issue_grant` rechecks `permit_status` | Preserved | `test_deny_and_review_never_issue` (V3), `test_no_permit_no_grant` (V2) |
| 2 | Only the asset owner issues/revokes | `asset["owner"] == sender` | Preserved | `test_owner_and_wrong_wallet` |
| 3 | One grant per request, ever | `by_request` uniqueness | Preserved | `test_duplicate_request_and_bounds` |
| 4 | TTL bounded 60s–30d; quota 1–100 | range checks at issue | Preserved | `test_duplicate_request_and_bounds` |
| 5 | Consumption is actor-bound | `actor == grant["actor"]` | Preserved | `test_owner_and_wrong_wallet` |
| 6 | Challenge digests are globally single-use | `by_challenge` uniqueness | Preserved | `test_quota_and_challenge_replay` |
| 7 | Quota never exceeds `max_uses` | `used < max_uses` before increment | Preserved | `test_quota_and_challenge_replay` |
| 8 | Every consume/deliver rechecks live state (not revoked, not expired, permit current incl. policy version) | `_live()` | Preserved, extended with `expired_finalized` | `test_stale_policy_blocks_delivery`, `test_expire_finalizes_terminally_and_permissionlessly` |
| 9 | Revocation is selective per grant | per-grant `revoked` flag | Preserved | `test_selective_revocation_simultaneous_grants` |
| 10 | Receipts bind asset, policy version, content digest, challenge, use number | receipt record at consume | Preserved | `test_challenge_format_and_receipt_binding`, `test_two_asset_isolation` |
| 11 | DENY/REVIEW never produce access | no permit → no grant → no receipt | Preserved | `test_deny_and_review_never_issue` + live DENY demo step |
| 12 | No funds held; no second AI judge | gate is accounting-only | Preserved | code review; `stats()` shape test |

## New V3 invariants

| # | Invariant | Mechanism | Proving test |
|---|---|---|---|
| 13 | Expiry can be finalized on-chain as an irreversible terminal state | `expire_grant` (permissionless; rejects before TTL, after revoke, or twice) sets `expired_finalized` + `expired_at`; `_live()` excludes finalized grants forever | `test_expire_finalizes_terminally_and_permissionlessly`, `test_expire_before_ttl_rejected`, `test_expire_revoked_rejected_and_revoke_expired_rejected` |
| 14 | Lifecycle state is derivable in one deterministic view with fixed precedence | `grant_status`: REVOKED > EXPIRED > EXHAUSTED > PERMIT_LOST > ACTIVE, plus remaining quota/seconds | `test_status_active_and_exhausted`, `test_status_revoked_precedence`, `test_stale_policy_blocks_delivery` |
| 15 | A delivery backend can verify a receipt in one call; validity requires every binding | `verify_receipt` checks actor, challenge, asset, digest, policy version, use-within-quota, and live grant; `valid` is the conjunction | `test_verify_receipt_valid`, `test_verify_receipt_wrong_actor_and_challenge`, `test_verify_receipt_after_revoke_and_expiry`, `test_verify_receipt_tampered_binding` |
| 16 | Assets are isolated: receipts/grants of one asset never verify or deliver for another | per-grant asset/digest binding + `verify_receipt` asset/digest checks | `test_two_asset_isolation` + live two-asset demo |
| 17 | Delivery is claimed exactly once, on-chain | `claim_delivery` records the first claim atomically; any second claim reverts ("delivery already claimed"); `verify_receipt` requires `not_yet_claimed`. This replaces the V2 Redis SET NX retention assumption for the claim path: the chain is the claim store | `test_claim_delivery_one_time`, `test_claim_wrong_actor_and_dead_grant`, `test_claim_asset_isolation` + live claim/double-claim demo |
| 18 | The last quota unit has exactly one winner | atomic `used` increment inside `consume_access`; racing consumes serialize on-chain and the loser reverts ("quota exhausted") | `test_quota_race_last_unit` + live quota-race demo |
| 19 | A grant that is both revoked and expired stays terminally dead on every path | `_live()` false; `grant_status` precedence REVOKED; `expire_grant`/`claim_delivery`/`consume_access` all reject | `test_expired_and_revoked_simultaneously` + live demo |

## Changed implementation detail

| Area | V2 | V3 | Why |
|---|---|---|---|
| Clock | `datetime.now(timezone.utc)` wall time | transaction time via `gl.message_raw["datetime"]` | Identical for every validator executing the call; removes wall-clock skew between nodes from expiry decisions |
| Revoke after expiry-finalization | n/a | rejected ("already expired") | Terminal states are mutually exclusive; audit trail stays unambiguous |
| `stats()` | grants, receipts, rights_address | + `expired` count | finalized-expiry volume is auditable |

## Live verification (Studionet, V3 demo)

The V3 demo closes four items the V2 milestone left unverified
(`docs/V2_MILESTONE.md`, "Remaining live coverage"): separate-asset isolation,
live DENY grant-issuance rejection, duplicate challenge rejection, and
simultaneous active grants before selective revocation. Transaction hashes and
readbacks: `docs/ONCHAIN_EVIDENCE_V3.md` and `tests/studionet-v3-transcript.txt`.
