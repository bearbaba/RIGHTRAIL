"""RIGHTRAIL V3 Studionet demo against the live RightsRail AI-permit contract.

Single Muse wallet acts as asset owner and requester (RightsRail permits this;
cross-wallet paths are covered by unit tests and the V2 production evidence).
Steps: publish 2 assets -> PERMIT requests -> simultaneous grants -> consume ->
duplicate challenge (expect rejection) -> verify_receipt -> selective revoke ->
second grant still delivers -> DENY request -> grant issuance rejected ->
short-TTL grant -> expire_grant finalization -> consume rejected -> readbacks.
Every write waits for finalization; expected rejections are recorded with their
real receipt status. Key handling matches deploy_v3.py.
"""
import hashlib
import json
import os
import sys
import time

from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

KEY_PATH = os.path.expanduser("~/.local/share/open-math/muse-agent.key")
EXPECTED = "0x5ca25dEE4373049BC99767Ea64644FC97a2b9CF0"
RIGHTS_RAIL = "0xef37288aB08A30697841C4fFe93C1D71E23C464b"
GATE = os.environ["RIGHTRAIL_V3_GATE"]

POLICY = ("This synthetic education pack may be used for noncommercial classroom "
          "education and private study when the creator is credited as "
          "'RIGHTRAIL demo creator'. Commercial use, resale, and redistribution "
          "are forbidden.")
USAGE_OK = ("I will use this pack in a free noncommercial classroom lesson for "
            "students, without charging any fees, and I will not redistribute "
            "the files to anyone.")
ATTRIBUTION = ("Credit line 'RIGHTRAIL demo creator' shown on the first slide "
               "and in the lesson handout.")
USAGE_DENY = ("I will resell this pack inside my paid online course and charge "
              "students for access to the files.")
ATTRIBUTION_DENY = "No credit will be shown."


def load_account():
    with open(KEY_PATH, "r", encoding="utf-8") as fh:
        key = fh.read().strip()
    acct = create_account(key)
    assert acct.address.lower() == EXPECTED.lower(), f"wallet mismatch: {acct.address}"
    return acct


def main() -> int:
    account = load_account()
    me = account.address
    client = create_client(chain=studionet, account=account)
    log = []

    def write(label, addr, fn, args, expect_fail=False):
        est = client.estimate_transaction_fees()
        fees = {"distribution": est["distribution"], "feeValue": est["feeValue"]}
        tx = client.write_contract(address=addr, function_name=fn, args=args,
                                   account=account, fees=fees)
        receipt = client.wait_for_transaction_receipt(tx, wait_until="finalized", retries=300)
        line = f"{label}: tx={tx} status={receipt.get('status')} result={receipt.get('result')}"
        print(line, flush=True)
        log.append(line)
        return tx, receipt

    def read(addr, fn, args):
        out = client.read_contract(address=addr, function_name=fn, args=args, account=account)
        print(f"read {fn}{args} -> {out}", flush=True)
        log.append(f"read {fn}{args} -> {out}")
        return out

    def totals():
        return json.loads(read(RIGHTS_RAIL, "totals", []))

    print("wallet:", me, "gate:", GATE, flush=True)
    read(GATE, "stats", [])
    base = totals()

    digest1 = hashlib.sha256(b"RIGHTRAIL V3 synthetic education pack one").hexdigest()
    digest2 = hashlib.sha256(b"RIGHTRAIL V3 synthetic education pack two").hexdigest()
    write("publish asset A", RIGHTS_RAIL, "publish_asset",
          ["V3 Demo Pack Alpha", digest1, POLICY])
    asset_a = base["assets"] + 1
    write("publish asset B", RIGHTS_RAIL, "publish_asset",
          ["V3 Demo Pack Beta", digest2, POLICY])
    asset_b = base["assets"] + 2
    read(RIGHTS_RAIL, "get_asset", [asset_a])

    req_base = totals()["requests"]
    write("request A1 (educational)", RIGHTS_RAIL, "request_usage", [asset_a, USAGE_OK, ATTRIBUTION])
    req_a1 = req_base + 1
    write("adjudicate A1", RIGHTS_RAIL, "adjudicate", [req_a1])
    read(RIGHTS_RAIL, "get_request", [req_a1])

    write("request A2 (educational)", RIGHTS_RAIL, "request_usage", [asset_a, USAGE_OK, ATTRIBUTION])
    req_a2 = req_base + 2
    write("adjudicate A2", RIGHTS_RAIL, "adjudicate", [req_a2])
    read(RIGHTS_RAIL, "get_request", [req_a2])

    write("issue grant1 (A1, 3600s, 2 uses)", GATE, "issue_grant", [req_a1, 3600, 2])
    write("issue grant2 (A2, 3600s, 1 use)", GATE, "issue_grant", [req_a2, 3600, 1])
    g1 = read(GATE, "grant_for_request", [req_a1])
    g2 = read(GATE, "grant_for_request", [req_a2])
    read(GATE, "grant_status", [g1])
    read(GATE, "grant_status", [g2])

    c1 = hashlib.sha256(b"v3-challenge-one").hexdigest()
    write("consume grant1 c1", GATE, "consume_access", [g1, c1])
    r1 = read(GATE, "receipt_for_challenge", [c1])
    write("consume grant1 c1 again (expect rejection)", GATE, "consume_access", [g1, c1], expect_fail=True)
    read(GATE, "verify_receipt", [r1, me, c1])
    write("claim delivery r1 (on-chain one-time)", GATE, "claim_delivery", [r1])
    read(GATE, "delivery_claim", [r1])
    write("claim delivery r1 again (expect rejection)", GATE, "claim_delivery", [r1], expect_fail=True)
    read(GATE, "verify_receipt", [r1, me, c1])

    write("revoke grant1", GATE, "revoke_grant", [g1])
    read(GATE, "grant_status", [g1])
    read(GATE, "verify_receipt", [r1, me, c1])
    read(GATE, "can_consume", [g2, me])

    c2 = hashlib.sha256(b"v3-challenge-two").hexdigest()
    write("consume grant2 c2 (quota race: wins last unit)", GATE, "consume_access", [g2, c2])
    r2 = read(GATE, "receipt_for_challenge", [c2])
    c2b = hashlib.sha256(b"v3-challenge-two-racer").hexdigest()
    write("consume grant2 c2b (quota race: expect rejection)", GATE, "consume_access", [g2, c2b], expect_fail=True)
    read(GATE, "verify_receipt", [r2, me, c2])
    read(GATE, "grant_status", [g2])

    # Two-asset isolation: asset B grant + receipt binds digest2.
    req_base = totals()["requests"]
    write("request B1 (educational)", RIGHTS_RAIL, "request_usage", [asset_b, USAGE_OK, ATTRIBUTION])
    req_b1 = req_base + 1
    write("adjudicate B1", RIGHTS_RAIL, "adjudicate", [req_b1])
    read(RIGHTS_RAIL, "get_request", [req_b1])
    write("issue grant3 (B1, 3600s, 1 use)", GATE, "issue_grant", [req_b1, 3600, 1])
    g3 = read(GATE, "grant_for_request", [req_b1])
    c3 = hashlib.sha256(b"v3-challenge-three").hexdigest()
    write("consume grant3 c3", GATE, "consume_access", [g3, c3])
    r3 = read(GATE, "receipt_for_challenge", [c3])
    read(GATE, "verify_receipt", [r3, me, c3])
    read(GATE, "verify_receipt", [r3, me, c1])  # cross-asset misuse: expect invalid
    write("claim delivery r3 (asset B, independent)", GATE, "claim_delivery", [r3])
    read(GATE, "delivery_claim", [r3])

    # DENY path: commercial resale request must not yield a grant.
    req_base = totals()["requests"]
    write("request DENY (commercial resale)", RIGHTS_RAIL, "request_usage",
          [asset_a, USAGE_DENY, ATTRIBUTION_DENY])
    req_deny = req_base + 1
    write("adjudicate DENY", RIGHTS_RAIL, "adjudicate", [req_deny])
    read(RIGHTS_RAIL, "get_request", [req_deny])
    write("issue grant from DENY (expect rejection)", GATE, "issue_grant",
          [req_deny, 3600, 1], expect_fail=True)
    read(GATE, "grant_for_request", [req_deny])

    # Expiry finalization: short TTL grant, wait, expire, consume rejected.
    req_base = totals()["requests"]
    write("request A3 (educational)", RIGHTS_RAIL, "request_usage", [asset_a, USAGE_OK, ATTRIBUTION])
    req_a3 = req_base + 1
    write("adjudicate A3", RIGHTS_RAIL, "adjudicate", [req_a3])
    read(RIGHTS_RAIL, "get_request", [req_a3])
    write("issue grant4 (A3, 60s, 1 use)", GATE, "issue_grant", [req_a3, 60, 1])
    g4 = read(GATE, "grant_for_request", [req_a3])
    # Expired+revoked simultaneously: grant5 revoked now, both pass TTL together.
    req_base = totals()["requests"]
    write("request A4 (educational)", RIGHTS_RAIL, "request_usage", [asset_a, USAGE_OK, ATTRIBUTION])
    req_a4 = req_base + 1
    write("adjudicate A4", RIGHTS_RAIL, "adjudicate", [req_a4])
    read(RIGHTS_RAIL, "get_request", [req_a4])
    write("issue grant5 (A4, 60s, 2 uses)", GATE, "issue_grant", [req_a4, 60, 2])
    g5 = read(GATE, "grant_for_request", [req_a4])
    c5 = hashlib.sha256(b"v3-challenge-five").hexdigest()
    write("consume grant5 c5", GATE, "consume_access", [g5, c5])
    r5 = read(GATE, "receipt_for_challenge", [c5])
    write("revoke grant5 (before TTL)", GATE, "revoke_grant", [g5])
    print("waiting 75s for TTL expiry...", flush=True)
    time.sleep(75)
    read(GATE, "grant_status", [g5])  # revoked AND expired: expect REVOKED
    write("expire grant5 (expect rejection: already revoked)", GATE, "expire_grant", [g5], expect_fail=True)
    write("claim r5 (expect rejection: grant not live)", GATE, "claim_delivery", [r5], expect_fail=True)
    read(GATE, "grant_status", [g4])
    write("expire grant4", GATE, "expire_grant", [g4])
    read(GATE, "grant_status", [g4])
    c4 = hashlib.sha256(b"v3-challenge-four").hexdigest()
    write("consume expired grant4 (expect rejection)", GATE, "consume_access", [g4, c4], expect_fail=True)

    read(GATE, "stats", [])
    read(GATE, "grant_status", [g1])
    read(GATE, "grant_status", [g2])
    read(GATE, "grant_status", [g3])
    read(GATE, "grant_status", [g4])
    read(GATE, "grant_status", [g5])
    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tests",
                            "studionet-v3-transcript.txt")
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(log) + "\n")
    print("transcript:", out_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
