# RIGHTRAIL — AI-consensus usage rights and on-chain access control

**Define rights. Request usage. Verify permission.**

RIGHTRAIL is an open-source GenLayer Studionet dApp that links creator-declared, versioned usage policies to **consequential access to a protected synthetic resource**. A requester signs a usage request; a GenLayer Intelligent Contract independently adjudicates `PERMIT`, `DENY`, or `REVIEW` through comparative AI consensus. A separate Gate contract performs a fresh cross-contract permit check before persisting a wallet-bound access receipt. The protected-content API verifies live permission, matching receipt, an EIP-191 wallet signature, and the exact content SHA-256.

## V2 — scoped grants and one-time delivery (Studionet)

[Unified V2 workspace](https://rightrail.vercel.app/) · [Read-only Audit Evidence](https://rightrail.vercel.app/#evidence) · [Legacy V1 archive](https://rightrail.vercel.app/legacy.html) · [V2 evidence and limitations](docs/V2_MILESTONE.md) · [ScopedRightsGate source](contracts/scoped_rights_gate.py)

V2 extends the original AI permit with creator-issued per-request grants, bounded TTL and quota, atomic on-chain challenge receipts, selective revocation, and wallet-bound one-time delivery using Redis SET NX. It preserves the existing AI adjudication and does not replace it with a second AI judge.

- Grant #1: issued from PERMIT #5; one of two uses consumed; content delivered; revoked while one unit remained. Independent latest-final reads verified both consumption and delivery denied after revocation.
- Grant #2: issued from PERMIT #6; one of one uses consumed. User-run production replay test observed one HTTP 200 and three HTTP 409 responses, with no content in blocked responses. On-chain issue and consume transactions independently verified.
- Grant #3: distinct requester B received the same asset after Grant #1 was revoked. Actual expiry is 2026-11-26T06:43:25Z; one of two uses remains. Independent latest-final checks before and after expiry verified cross-wallet denial and expiry despite one unused quota unit and a current AI permit. See [CI post-expiry readback](https://github.com/bearbaba/RIGHTRAIL/actions/runs/45765958498). Separate-asset isolation and additional live negative tests remain unverified. V2 one-time delivery assumes durable Redis claim retention and does not revoke already downloaded bytes.
- **V2 edited milestone demo:** https://youtu.be/bW1aYiJu6HI — unified workspace, historical replay evidence and live grant lifecycle readback. The original video below is V1.

## V3 — on-chain one-time claims, asset isolation, live negative proofs (Studionet)

V3 adds `ScopedRightsGateV3`, a new gate anchored to the same RightsRail
AI-permit contract. The V1/V2 contracts and production workspace are unchanged.

- **On-chain one-time delivery claim** (`claim_delivery`): the first claim for a
  receipt wins atomically on-chain; a second claim is rejected on-chain. This
  removes the V2 Redis SET NX retention assumption from the claim path — the
  chain is the claim store.
- **Terminal expiry finalization** (`expire_grant`): anyone can finalize a
  TTL-expired grant into an irreversible EXPIRED state with an on-chain audit
  record, instead of relying on clock checks alone.
- **Lifecycle + verification views**: `grant_status` (ACTIVE / EXHAUSTED /
  EXPIRED / REVOKED / PERMIT_LOST) and `verify_receipt` (single-call structured
  verification binding actor, challenge, asset, digest, policy version, quota,
  live permit, and unclaimed state).
- **Live proofs closing the V2 gaps**: two-asset isolation, duplicate-challenge
  rejection, quota race for the last unit, DENY issuance rejection,
  expired+revoked simultaneously, and simultaneous grants under selective
  revocation — all with finalized Studionet transactions.

- **V3 gate:** `0xa837De2e8CB6EcDd1b8361aa220cf22Fd7085f73` — https://explorer-studio.genlayer.com/address/0xa837De2e8CB6EcDd1b8361aa220cf22Fd7085f73
- **V3 deploy tx:** `0x964457856ccb90095a5b6999e7954d044134ebabfc730cae7e02391913c9599f` — https://explorer-studio.genlayer.com/tx/0x964457856ccb90095a5b6999e7954d044134ebabfc730cae7e02391913c9599f
- **Evidence:** [docs/ONCHAIN_EVIDENCE_V3.md](docs/ONCHAIN_EVIDENCE_V3.md) · [invariants V2→V3](docs/INVARIANTS-V2-V3.md) · [milestone report](docs/V3_MILESTONE.md)
- **Tests:** `python -m unittest discover -s tests -p 'test_*.py' -v` — V3 gate suite: 23 tests, all passing (2026-12-07); `genvm-lint check contracts/scoped_rights_gate_v3.py` passes (15 methods).

## Try it / reviewer links

- **App:** https://rightrail.vercel.app/
- **90-second edited demonstration (Creator + Requester):** https://www.youtube.com/watch?v=VBQ-TrTiwCU
- **Reviewer guide:** [REVIEWER.md](REVIEWER.md)
- **Network:** GenLayer Studionet, chain ID **61999** (testnet only)
- **RightsRail:** `0xef37288aB08A30697841C4fFe93C1D71E23C464b` — https://explorer-studio.genlayer.com/address/0xef37288aB08A30697841C4fFe93C1D71E23C464b
- **RightsAccessGate:** `0xCA57aF8cEe6d83029700A859cBaf93506839364E` — https://explorer-studio.genlayer.com/address/0xCA57aF8cEe6d83029700A859cBaf93506839364E
- **Source:** [contracts/rights_rail.py](contracts/rights_rail.py), [contracts/access_gate.py](contracts/access_gate.py), [src/main.js](src/main.js), [api/](api/)

## Original V1 signed application workflow

1. Creator publishes Asset #1, **Aurora Education Pack**, including a local SHA-256 and an on-chain policy. The creator subsequently signs policy revisions; the current demonstrated version is **v3**.
2. A **different requester wallet** signs a detailed noncommercial educational-use request (Request **#4**) under policy v3.
3. `adjudicate(4)` compares AI decisions using `gl.eq_principle.prompt_comparative`; its persisted verdict is **PERMIT**. Text and policies remain untrusted inputs and ambiguity must resolve to **REVIEW**, not permission.
4. `RightsAccessGate` checks `RightsRail.permit_status()` against **latest policy state** and records a wallet-bound receipt (Receipt **#2** for Request #4). A historical receipt alone never grants current access.
5. The requester signs an EIP-191 message; the backend enforces current policy version, same-wallet request and receipt, validated signature and matching content digest. The recorded UI reaches **ACCESS VERIFIED** for the synthetic pilot content.

The edited demo shows the persisted request, consensus verdict, receipt and protected-content result. It omits some signature/waiting footage; it is not proof of every negative-path test. Full contract methods, source, and reproducible checks are linked below.

## Why GenLayer matters

Ordinary deterministic contracts cannot reliably interpret open-ended use clauses, attribution plans and exceptional cases. RightsRail locks the written policy and request version, has independent validators interpret the same inputs through GenLayer comparative consensus, and persists a decision that controls a separate on-chain Gate and a real backend response. This is a use-specific permission and access workflow, **not** a general web-page classifier.

## Original V1 policy revision and conservative denials

- Only the asset's creator wallet may call `update_policy` or `retire_asset`.
- Changing the asset's version invalidates every older request, even one historically marked PERMIT. Existing receipts remain archived but lose authority.
- Gate refuses unpermitted/wrong-wallet/duplicate receipt operations. Backend fails closed on invalid current permission, absent receipt, bad signature, chain mismatch, or digest mismatch.
- DENY and REVIEW do not grant permission. No contract monitors future user compliance, and changes are **asset-wide**, not selective per-user revocations.

## Tests and reproducible evidence

- [V2 unified workspace, browser smoke and independent expiry verification](https://github.com/bearbaba/RIGHTRAIL/actions/runs/45765958498)

Historical V1 evidence:

- [Current CI — 19/19 JavaScript tests and build](https://github.com/bearbaba/RIGHTRAIL/actions/runs/41067255581)
- [Deployed RightsRail + Gate schemas/source/constructor linked and read back](https://github.com/bearbaba/RIGHTRAIL/actions/runs/41051709427)
- [Earlier signed Gate receipt and cross-wallet verification](https://github.com/bearbaba/RIGHTRAIL/actions/runs/41057189846)
- [Prior asset policy v2 invalidated historical PERMIT and receipt](https://github.com/bearbaba/RIGHTRAIL/actions/runs/41063113456)
- [Production negative signed-wallet proof](https://github.com/bearbaba/RIGHTRAIL/actions/runs/41058190687)
- [Studionet live contract evidence (historical deployment snapshot)](docs/STUDIONET_LIVE_EVIDENCE.md)
- [Security boundaries](docs/SECURITY.md)

Local checks:

```bash
npm install
npm test
npm run build
python -m unittest discover -s tests -p 'test_*.py' -v
npm run preflight:studionet
```

CI and static unit tests do not substitute for independent on-chain finality or real wallet signatures. Deployment readbacks use `LATEST_FINAL`. Frontend signing verifies the resulting persisted state rather than treating a broadcast or `FINALIZED` alone as a successful decision.

## Scope and limitations

**Experimental testnet only.** The creator self-asserts control of the asset; RIGHTRAIL does **not** independently certify legal copyright ownership or issue an enforceable legal license. It protects **one configured synthetic server-side content asset**, not arbitrary uploads or universally copy-protected media. The short-lived EIP-191 proof is not a durable, one-use authentication session and must not be interpreted as DRM or a proof that the requester complied with their promised attribution. No escrow, custodial funds, token approvals, or production/mainnet guarantees.

MetaMask has displayed a malicious-site warning during signing; a [false-positive review request](https://github.com/MetaMask/eth-phishing-detect/issues/307121) is open, **not yet resolved**. Reviewers should independently evaluate trust and should never bypass a security warning merely because this README asks them to.

RIGHTRAIL is a distinct project from RELYNX / RELYNX Console; no duplicate contribution or recycled code submission is claimed.
