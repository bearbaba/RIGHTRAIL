"""Deploy ScopedRightsGateV3 to GenLayer Studionet, anchored to the live RightsRail.

Key handling: reads the Muse agent key from ~/.local/share/open-math/muse-agent.key
(0600, outside the repo), asserts the derived address, estimates fees before
sending, and never resends an uncertain transaction without checking chain state.
"""
import hashlib
import os
import sys

from eth_account import Account
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

KEY_PATH = os.path.expanduser("~/.local/share/open-math/muse-agent.key")
EXPECTED = "0x5ca25dEE4373049BC99767Ea64644FC97a2b9CF0"
RIGHTS_RAIL = "0xef37288aB08A30697841C4fFe93C1D71E23C464b"
HERE = os.path.dirname(os.path.abspath(__file__))
CONTRACT = os.path.join(HERE, "..", "contracts", "scoped_rights_gate_v3.py")


def load_account():
    with open(KEY_PATH, "r", encoding="utf-8") as fh:
        key = fh.read().strip()
    acct = create_account(key)
    assert acct.address.lower() == EXPECTED.lower(), f"wallet mismatch: {acct.address}"
    return acct


def main() -> int:
    with open(CONTRACT, "r", encoding="utf-8") as fh:
        code = fh.read()
    print("contract sha256:", hashlib.sha256(code.encode()).hexdigest())
    account = load_account()
    print("deployer:", account.address)
    client = create_client(chain=studionet, account=account)
    est = client.estimate_transaction_fees()
    fees = {"distribution": est["distribution"], "feeValue": est["feeValue"]}
    print("estimated feeValue (wei):", est["feeValue"])
    tx = client.deploy_contract(code=code, args=[RIGHTS_RAIL], account=account, fees=fees)
    print("deploy tx:", tx)
    receipt = client.wait_for_transaction_receipt(tx, wait_until="finalized", retries=300)
    print("status:", receipt.get("status"), "result:", receipt.get("result"))
    addr = receipt.get("recipient") or receipt.get("contract_address")
    print("gate v3 address:", addr)
    stats = client.read_contract(address=addr, function_name="stats", args=[], account=account)
    print("stats readback:", stats)
    return 0


if __name__ == "__main__":
    sys.exit(main())
