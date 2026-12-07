"""RIGHTRAIL V3 demo part 2: expiry finalization + expired-and-revoked proofs.

Part 1 (demo_v3.py) stopped on a transient Studionet RPC 502 during a read,
after the DENY issuance rejection. This continuation re-reads chain state,
then runs only the remaining expiry phase. Reads retry on transient RPC
errors; a broadcast tx is never resent — receipt waits retry on the same hash.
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
ASSET_A = 7

USAGE_OK = ("I will use this pack in a free noncommercial classroom lesson for "
            "students, without charging any fees, and I will not redistribute "
            "the files to anyone.")
ATTRIBUTION = ("Credit line 'RIGHTRAIL demo creator' shown on the first slide "
               "and in the lesson handout.")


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
    log = ["== PART 2 (resumed after transient RPC 502 in part 1) =="]

    def read(addr, fn, args):
        last = None
        for attempt in range(6):
            try:
                out = client.read_contract(address=addr, function_name=fn, args=args, account=account)
                print(f"read {fn}{args} -> {out}", flush=True)
                log.append(f"read {fn}{args} -> {out}")
                return out
            except Exception as exc:  # transient RPC errors (e.g. 502) retry reads only
                last = exc
                print(f"read {fn} attempt {attempt + 1} failed: {exc}; retrying", flush=True)
                time.sleep(10)
        raise last

    def write(label, addr, fn, args):
        est = None
        for attempt in range(6):
            try:
                est = client.estimate_transaction_fees()
                break
            except Exception as exc:
                print(f"fee estimate attempt {attempt + 1} failed: {exc}; retrying", flush=True)
                time.sleep(10)
        fees = {"distribution": est["distribution"], "feeValue": est["feeValue"]}
        tx = client.write_contract(address=addr, function_name=fn, args=args,
                                   account=account, fees=fees)
        receipt = None
        for attempt in range(4):
            try:
                receipt = client.wait_for_transaction_receipt(tx, wait_until="finalized", retries=300)
                break
            except Exception as exc:
                print(f"receipt wait attempt {attempt + 1} failed: {exc}; re-waiting same tx", flush=True)
                time.sleep(10)
        line = f"{label}: tx={tx} status={receipt.get('status')} result={receipt.get('result')}"
        print(line, flush=True)
        log.append(line)
        return tx, receipt

    def totals():
        return json.loads(read(RIGHTS_RAIL, "totals", []))

    read(GATE, "stats", [])
    base = totals()
    read(RIGHTS_RAIL, "get_asset", [ASSET_A])

    write("request A3 (educational)", RIGHTS_RAIL, "request_usage", [ASSET_A, USAGE_OK, ATTRIBUTION])
    req_a3 = base["requests"] + 1
    write("adjudicate A3", RIGHTS_RAIL, "adjudicate", [req_a3])
    read(RIGHTS_RAIL, "get_request", [req_a3])
    write("issue grant4 (A3, 60s, 1 use)", GATE, "issue_grant", [req_a3, 60, 1])
    g4 = read(GATE, "grant_for_request", [req_a3])

    base = totals()
    write("request A4 (educational)", RIGHTS_RAIL, "request_usage", [ASSET_A, USAGE_OK, ATTRIBUTION])
    req_a4 = base["requests"] + 1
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
    write("expire grant5 (expect rejection: already revoked)", GATE, "expire_grant", [g5])
    write("claim r5 (expect rejection: grant not live)", GATE, "claim_delivery", [r5])
    read(GATE, "grant_status", [g4])
    write("expire grant4", GATE, "expire_grant", [g4])
    read(GATE, "grant_status", [g4])
    c4 = hashlib.sha256(b"v3-challenge-four").hexdigest()
    write("consume expired grant4 (expect rejection)", GATE, "consume_access", [g4, c4])

    read(GATE, "stats", [])
    for gid in (1, 2, 3, 4, 5):
        read(GATE, "grant_status", [gid])
    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tests",
                            "studionet-v3-transcript-part2.txt")
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(log) + "\n")
    print("transcript part2:", out_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
