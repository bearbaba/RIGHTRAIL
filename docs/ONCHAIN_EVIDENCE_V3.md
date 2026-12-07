# RIGHTRAIL V3 — on-chain evidence (Studionet, 2026-12-07)

Network: GenLayer Studionet (chain 61999). Explorer: https://explorer-studio.genlayer.com
Signer: linked Muse agent wallet `0x5ca25dEE4373049BC99767Ea64644FC97a2b9CF0`.
Submission account: bearcrypto2021 (participant #265).
Full transcript: `tests/studionet-v3-transcript.txt` (part 1 + part 2; part 1
stopped on a transient RPC 502 during a read, part 2 resumed from chain state).

## Contracts

| Contract | Address | Deploy tx |
|---|---|---|
| RightsRail (V1, unchanged) | `0xef37288aB08A30697841C4fFe93C1D71E23C464b` | — (V1) |
| ScopedRightsGateV3 (new) | `0xa837De2e8CB6EcDd1b8361aa220cf22Fd7085f73` | `0x964457856ccb90095a5b6999e7954d044134ebabfc730cae7e02391913c9599f` |

V3 contract source sha256: `da19c7e98a420bb9ef447f86e1e45b8ead2a7ca9cf658c34e5e06398a543b7f2`.
Deploy readback: `stats() -> {"claims":0,"expired":0,"grants":0,"receipts":0,"rights_address":"0xef37288ab08a30697841c4ffe93c1d71e23c464b"}`.

## Demo transactions (all finalized; rejections = MAJORITY_AGREE + execution ERROR)

| Step | Tx | Result |
|---|---|---|
| Publish asset #7 (Alpha) | `0x9d2a798a859596b5baaf0665066f96100bc5efc79c371ab6b84dbefaa5f7754b` | asset 7, digest `e0b44807…ace6c` |
| Publish asset #8 (Beta) | `0xcd60cab6d041002b34c9b2cfefe017784bae0f33bda4295c0d42473618e5d270` | asset 8, digest `e8baf370…448d2` |
| Request #9 + adjudicate | `0xb590cf6dd49dd06a71e754dacbe04835aadf4f8e6ad14fb361d0fa915701e74d` / `0x069a11d29f675ede82668a541f6a5c503b5bd031f22881bf562d0e1354c6adc4` | **PERMIT** |
| Request #10 + adjudicate | `0xa07ad3e9ac343b05a2ebc59bfc12a72ce26b602431d7ed21b1d4a01fbb0448d4` / `0xa08a4c85ca91d96c8890e38589b1ffb2173c8ad11d5609564f7ea009a6c62266` | **PERMIT** |
| Issue grant #1 (req 9, 3600s, 2) | `0xa7881f42a1986b9c0873e68fea5435f3e2709aab04e2681dc2a35cda6174e1b8` | ACTIVE |
| Issue grant #2 (req 10, 3600s, 1) | `0x8fbebecc11c7a5bbfbc1a2d5c0a980739e312c6c2dae458644dc05488207a84a` | ACTIVE (simultaneous with #1) |
| Consume grant #1 (challenge c1) | `0x5f412e69d8c87fc19230d4db593da30e35867afd56fddcdffd8f5a55669b283b` | receipt #1 |
| Consume c1 again | `0x05bb1aa02667989fb3e29bbcc64d2ed36a4345147bb59feb3c527e0cb91ea215` | **rejected** (execution ERROR; no new receipt) |
| Claim delivery receipt #1 | `0xd18935904b5621e16cb4b47b5820899541fa4a1571bafef792200c5d973011c0` | claimed on-chain |
| Claim receipt #1 again | `0x0461271dc245161c773f026ff0d4230027120c2ffddf8baea386501dc6d79825` | **rejected** (execution ERROR; `verify_receipt` → `claimed:true, valid:false`) |
| Revoke grant #1 | `0xf5a79073e2b63c87c0807b783a82dce3a148d02f4a6e745d9f221d42f4e713e2` | REVOKED; grant #2 `can_consume=true` |
| Consume grant #2 (race winner) | `0xbead48406a0e0059d00d643ddaa5a6b7cb378d252845acd15adc1b12b33b0882` | receipt #2, grant EXHAUSTED |
| Consume grant #2 (race loser) | `0x7bee733648e21e3514647c939e8398a820ad62f2cf7a11ecf1a8b30e7b983916` | **rejected** (execution ERROR; used stays 1) |
| Request #11 (asset 8) + adjudicate | `0x07aa04048148b5f52d918e156c15a2f7b16e89dd5607b708383302e5f1327228` / `0x54cc5c7be10756fb6d8eeb88807c27209b4db557ebe9dbb085870dc1ffa7c0d1` | **PERMIT** |
| Issue grant #3 + consume + claim | `0xc0921fefc5a1f79436d1861352674eb63c2af5156b92658c2fd75d03f2cbce72` / `0xb26458284f8f09537247fcfe860afeaa601b064a53bfe8302c40b25381b09387` / `0x073810190b6eb0a15e02a158c8984fd81aee10bc17522d3299488be957da4dd2` | receipt #3 (asset 8); cross-asset verify with asset-7 challenge → `valid:false`; B claim independent |
| Request #12 (commercial resale) + adjudicate | `0x459e3270ada582989591ddb2d7457f1e676e2a5136d97ed760f1034e562f2ce1` / `0xfd684f1045b736934b675513ea269d69e73e2c559885863198f11ad233b9a231` | **DENY** |
| Issue grant from DENY | `0x762d9162e53c24412139f0c0cfed66b4166e7e2d11cab1025c78dd8743b20c72` | **rejected** (execution ERROR; `grant_for_request(12)=0`) |
| Request #13 + adjudicate + grant #4 (60s) | `0x161b2cefb481e475d4e8e05a5d8948c1707ce296f24ffa603b55713b2e47f3b3` / `0xb6beb92cf235aa8bfe654287ea0a9ee61c83eb6e625c23a89c2ec42c464a8271` / `0xce26bb5170fbcfabf50cb5c4966d7c7ce6904fd19eb0304c1c8a5a610c66fe5c` | PERMIT, grant #4 |
| Request #14 + adjudicate + grant #5 (60s, 2) | `0xb76c3bc3846cf65a9b0e1f99458de0068299fa32b07defd760165b2c925cab99` / `0xe0ee6c96976498e61640870476319417f04d360553a62542c9af9dcea3335117` / `0x62cc6bb547616003ac2ba0916e08b815c30f9735f6ee23375856e5694c250a93` | PERMIT, grant #5 |
| Consume + revoke grant #5 | `0x1408e31a53ee216e553817c45dfb30bca0b9dc7afd1c63fe5bc944119ce43973` / `0xa766331b5b47157f7ce5f35f76bdabde815c174754a1e69c3babf795530ab134` | receipt #4, REVOKED before TTL |
| Expire grant #5 (revoked+expired) | `0xa41bab05530c8d3815739e27ef9981ba12ea66ed396f462d737603b16e5a1626` | **rejected** (execution ERROR; status REVOKED, seconds_remaining 0) |
| Claim receipt #4 (dead grant) | `0x1a380f07c19fb9a0b884b601d2957788eb51d295145fbfa6b4b3ba33923d595c` | **rejected** (execution ERROR) |
| Expire grant #4 | `0xa6c87eecc014797d1fe31fa5202b5e262a231322141db65f32822eb45a5c91b4` | SUCCESS; `expired_finalized:true` |
| Consume expired grant #4 | `0x642aa8b6f2671b27f2bfbd6e284b0c0d337094020271690cab78e0abc5a98f1c` | **rejected** (execution ERROR) |

## Final readbacks (read_contract, after finalization)

```
stats() -> {"claims":2,"expired":1,"grants":5,"receipts":4,"rights_address":"0xef37288ab08a30697841c4ffe93c1d71e23c464b"}
grant_status(1) -> state REVOKED    (used 1/2)
grant_status(2) -> state EXHAUSTED  (used 1/1)
grant_status(3) -> state EXHAUSTED  (asset 8, used 1/1)
grant_status(4) -> state EXPIRED    (expired_finalized true)
grant_status(5) -> state REVOKED    (seconds_remaining 0 — revoked AND expired)
```

## Tests & lint

- `python -m unittest discover -s tests -p 'test_*.py' -v` → V3 gate suite **23/23 pass** (2026-12-07).
- `genvm-lint check contracts/scoped_rights_gate_v3.py` → pass, **15 methods** (10 view, 5 write).

## Honest scope

Single demo wallet acts as asset owner and requester (RightsRail permits this;
cross-wallet behavior is covered by unit tests and the V2 production evidence
with distinct requesters). Quota race is proven as serialized on-chain
consumes for the last unit (chain ordering decides the winner). Testnet only;
no legal-ownership or DRM claim; already-delivered bytes cannot be recalled.
