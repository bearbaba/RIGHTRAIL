"""Exercise the V3 scoped gate with a stub runtime; not GenVM consensus.

Mirrors the V2 test harness style (tests/test_scoped_rights_gate.py): a fake
RightsRail view surface plus a patchable clock. V2 behaviors are re-asserted
against V3 (invariant preservation), then V3 additions are covered:
expire_grant terminal transition, grant_status lifecycle, verify_receipt
bindings, and two-asset isolation.
"""
import importlib.util
import json
import pathlib
import sys
import types
import unittest
from unittest.mock import patch


class Address:
    def __init__(self, value):
        self.as_hex = value.lower()


class TreeMap(dict):
    @classmethod
    def __class_getitem__(cls, args):
        return cls


class UserError(Exception):
    pass


OWNER = "0x" + "1" * 40
A = "0x" + "2" * 40
B = "0x" + "3" * 40
DIGEST1 = "a" * 64
DIGEST2 = "b" * 64


class Rights:
    """Fake RightsRail: asset 1 (digest a*) and asset 2 (digest b*).

    Requests: 1 -> asset1/A PERMIT, 2 -> asset1/B PERMIT, 3 -> asset1/A DENY,
    4 -> asset2/A PERMIT, 5 -> asset1/A REVIEW (permit false).
    """

    def __init__(self):
        self.active = True
        self.requests = {
            1: dict(asset_id=1, policy_version=1, requester=A, usage="classroom", attribution="credit"),
            2: dict(asset_id=1, policy_version=1, requester=B, usage="classroom", attribution="credit"),
            3: dict(asset_id=1, policy_version=1, requester=A, usage="resale", attribution="none"),
            4: dict(asset_id=2, policy_version=1, requester=A, usage="classroom", attribution="credit"),
            5: dict(asset_id=1, policy_version=1, requester=A, usage="ambiguous", attribution="maybe"),
        }
        self.permits = {1, 2, 4}

    def get_request(self, n):
        return json.dumps(self.requests[n])

    def get_asset(self, n):
        return json.dumps(dict(owner=OWNER, content_sha256=DIGEST1 if n == 1 else DIGEST2))

    def permit_status(self, n, actor):
        return self.active and n in self.permits and actor == self.requests[n]["requester"]

    def view(self):
        return self


class TestScopedGateV3(unittest.TestCase):
    def setUp(self):
        self.rights = Rights()
        self.gl = types.SimpleNamespace(
            Contract=object,
            public=types.SimpleNamespace(write=lambda fn: fn, view=lambda fn: fn),
            vm=types.SimpleNamespace(UserError=UserError),
            message=types.SimpleNamespace(sender_address=Address(OWNER)),
            message_raw={"datetime": "2026-12-07T00:00:00+00:00"},
            get_contract_at=lambda address: self.rights,
        )
        runtime = types.ModuleType("genlayer")
        runtime.gl, runtime.Address, runtime.TreeMap, runtime.u256 = self.gl, Address, TreeMap, int
        path = pathlib.Path(__file__).parents[1] / "contracts" / "scoped_rights_gate_v3.py"
        spec = importlib.util.spec_from_file_location("scoped_rights_gate_v3_test", path)
        self.mod = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"genlayer": runtime}):
            spec.loader.exec_module(self.mod)
        self.clock = 1000
        self.mod._now = lambda: self.clock
        self.g = self.mod.ScopedRightsGateV3(OWNER)
        for name in ("grants", "receipts", "claims", "by_request", "by_challenge"):
            setattr(self.g, name, TreeMap())

    def actor(self, who):
        self.gl.message.sender_address = Address(who)

    def issue(self, n=1, ttl=3600, uses=2):
        self.actor(OWNER)
        return self.g.issue_grant(n, ttl, uses)

    def status(self, gid):
        return json.loads(self.g.grant_status(gid))

    # ---- V2 invariants preserved ----

    def test_selective_revocation_simultaneous_grants(self):
        ga, gb = self.issue(1), self.issue(2)
        self.actor(A)
        r = self.g.consume_access(ga, "1" * 64)
        self.assertTrue(self.g.can_deliver(r, A))
        self.actor(OWNER)
        self.g.revoke_grant(ga)
        self.assertFalse(self.g.can_deliver(r, A))
        self.assertTrue(self.g.can_consume(gb, B))  # B's grant untouched

    def test_quota_and_challenge_replay(self):
        ga = self.issue(uses=2)
        self.actor(A)
        self.g.consume_access(ga, "1" * 64)
        with self.assertRaisesRegex(UserError, "challenge consumed"):
            self.g.consume_access(ga, "1" * 64)
        r = self.g.consume_access(ga, "2" * 64)
        self.assertTrue(self.g.can_deliver(r, A))
        with self.assertRaisesRegex(UserError, "quota exhausted"):
            self.g.consume_access(ga, "3" * 64)
        self.assertEqual(json.loads(self.g.get_grant(ga))["used"], 2)

    def test_owner_and_wrong_wallet(self):
        self.actor(B)
        with self.assertRaisesRegex(UserError, "asset owner only"):
            self.g.issue_grant(1, 3600, 1)
        ga = self.issue()
        self.actor(B)
        with self.assertRaisesRegex(UserError, "requester only"):
            self.g.consume_access(ga, "1" * 64)
        with self.assertRaisesRegex(UserError, "asset owner only"):
            self.g.revoke_grant(ga)
        self.assertEqual(self.g.receipt_count, 0)

    def test_deny_and_review_never_issue(self):
        for req in (3, 5):  # DENY and REVIEW fixtures
            with self.assertRaisesRegex(UserError, "no live AI permit"):
                self.issue(req)

    def test_duplicate_request_and_bounds(self):
        for ttl, uses in [(59, 1), (2592001, 1), (3600, 0), (3600, 101)]:
            with self.assertRaises(UserError):
                self.issue(ttl=ttl, uses=uses)
        self.issue()
        with self.assertRaisesRegex(UserError, "request already used"):
            self.issue()

    def test_challenge_format_and_receipt_binding(self):
        ga = self.issue()
        self.actor(A)
        with self.assertRaisesRegex(UserError, "invalid challenge"):
            self.g.consume_access(ga, "bad")
        r = self.g.consume_access(ga, "f" * 64)
        self.assertEqual(self.g.receipt_for_challenge("f" * 64), r)
        self.assertFalse(self.g.can_deliver(r, B))
        self.assertEqual(json.loads(self.g.get_receipt(r))["content_sha256"], DIGEST1)

    def test_stale_policy_blocks_delivery(self):
        ga = self.issue()
        self.actor(A)
        r = self.g.consume_access(ga, "1" * 64)
        self.rights.active = False
        self.assertFalse(self.g.can_deliver(r, A))
        self.assertEqual(self.status(ga)["state"], "PERMIT_LOST")

    # ---- V3: expire_grant ----

    def test_expire_before_ttl_rejected(self):
        ga = self.issue(ttl=60)
        with self.assertRaisesRegex(UserError, "not yet expired"):
            self.g.expire_grant(ga)

    def test_expire_finalizes_terminally_and_permissionlessly(self):
        ga = self.issue(ttl=60, uses=2)
        self.actor(A)
        r = self.g.consume_access(ga, "1" * 64)
        self.clock = 1061
        self.assertEqual(self.status(ga)["state"], "EXPIRED")  # by clock already
        self.actor(B)  # third party may finalize
        self.assertTrue(self.g.expire_grant(ga))
        st = self.status(ga)
        self.assertTrue(st["expired_finalized"])
        self.assertEqual(st["state"], "EXPIRED")
        self.assertFalse(self.g.can_deliver(r, A))
        self.assertFalse(self.g.can_consume(ga, A))
        self.actor(A)
        with self.assertRaisesRegex(UserError, "grant not live"):
            self.g.consume_access(ga, "2" * 64)
        with self.assertRaisesRegex(UserError, "already expired"):
            self.g.expire_grant(ga)
        self.assertEqual(json.loads(self.g.stats())["expired"], 1)

    def test_expire_revoked_rejected_and_revoke_expired_rejected(self):
        ga, gb = self.issue(1, ttl=60), self.issue(2, ttl=60)
        self.actor(OWNER)
        self.g.revoke_grant(ga)
        self.clock = 2000
        with self.assertRaisesRegex(UserError, "already revoked"):
            self.g.expire_grant(ga)
        self.g.expire_grant(gb)
        with self.assertRaisesRegex(UserError, "already expired"):
            self.g.revoke_grant(gb)

    # ---- V3: grant_status ----

    def test_status_active_and_exhausted(self):
        ga = self.issue(uses=1)
        st = self.status(ga)
        self.assertEqual((st["state"], st["remaining"], st["permit_live"]), ("ACTIVE", 1, True))
        self.assertEqual(st["seconds_remaining"], 3600)
        self.actor(A)
        self.g.consume_access(ga, "1" * 64)
        st = self.status(ga)
        self.assertEqual((st["state"], st["remaining"]), ("EXHAUSTED", 0))

    def test_status_revoked_precedence(self):
        ga = self.issue(uses=1)
        self.actor(A)
        self.g.consume_access(ga, "1" * 64)
        self.actor(OWNER)
        self.g.revoke_grant(ga)
        self.assertEqual(self.status(ga)["state"], "REVOKED")  # beats EXHAUSTED

    # ---- V3: verify_receipt ----

    def test_verify_receipt_valid(self):
        ga = self.issue()
        self.actor(A)
        r = self.g.consume_access(ga, "c" * 64)
        v = json.loads(self.g.verify_receipt(r, A, "c" * 64))
        self.assertTrue(v["valid"])
        self.assertTrue(all(v["checks"].values()))
        self.assertEqual(v["grant_state"], "ACTIVE")

    def test_verify_receipt_wrong_actor_and_challenge(self):
        ga = self.issue()
        self.actor(A)
        r = self.g.consume_access(ga, "c" * 64)
        v = json.loads(self.g.verify_receipt(r, B, "c" * 64))
        self.assertFalse(v["valid"])
        self.assertFalse(v["checks"]["actor_match"])
        v = json.loads(self.g.verify_receipt(r, A, "d" * 64))
        self.assertFalse(v["valid"])
        self.assertFalse(v["checks"]["challenge_match"])

    def test_verify_receipt_after_revoke_and_expiry(self):
        ga = self.issue(ttl=60)
        self.actor(A)
        r = self.g.consume_access(ga, "c" * 64)
        self.actor(OWNER)
        self.g.revoke_grant(ga)
        v = json.loads(self.g.verify_receipt(r, A, "c" * 64))
        self.assertFalse(v["valid"])
        self.assertFalse(v["checks"]["grant_live"])
        self.assertEqual(v["grant_state"], "REVOKED")

    def test_verify_receipt_tampered_binding(self):
        ga = self.issue()
        self.actor(A)
        r = self.g.consume_access(ga, "c" * 64)
        stored = json.loads(self.g.receipts[r])
        stored["asset_id"] = 2  # simulate corrupted/mismatched receipt record
        self.g.receipts[r] = json.dumps(stored)
        v = json.loads(self.g.verify_receipt(r, A, "c" * 64))
        self.assertFalse(v["valid"])
        self.assertFalse(v["checks"]["asset_match"])

    # ---- V3: two-asset isolation ----

    def test_two_asset_isolation(self):
        g1 = self.issue(1)  # asset 1
        g2 = self.issue(4)  # asset 2, same actor A
        self.actor(A)
        r1 = self.g.consume_access(g1, "1" * 64)
        r2 = self.g.consume_access(g2, "2" * 64)
        self.assertEqual(json.loads(self.g.get_receipt(r1))["content_sha256"], DIGEST1)
        self.assertEqual(json.loads(self.g.get_receipt(r2))["content_sha256"], DIGEST2)
        # Asset-2 receipt presented with asset-1 challenge must not verify.
        v = json.loads(self.g.verify_receipt(r2, A, "1" * 64))
        self.assertFalse(v["valid"])
        self.assertEqual(json.loads(self.g.verify_receipt(r2, A, "2" * 64))["asset_id"], 2)
        # Revoking asset-1 grant leaves asset-2 grant fully usable.
        self.actor(OWNER)
        self.g.revoke_grant(g1)
        self.assertTrue(self.g.can_deliver(r2, A))

    def test_stats_shape(self):
        self.issue()
        s = json.loads(self.g.stats())
        self.assertEqual(s["grants"], 1)
        self.assertEqual(s["receipts"], 0)
        self.assertEqual(s["expired"], 0)
        self.assertEqual(s["claims"], 0)
        self.assertEqual(s["rights_address"], OWNER)

    # ---- V3: on-chain one-time delivery claim (replaces Redis SET NX) ----

    def test_claim_delivery_one_time(self):
        ga = self.issue()
        self.actor(A)
        r = self.g.consume_access(ga, "c" * 64)
        self.assertTrue(json.loads(self.g.verify_receipt(r, A, "c" * 64))["valid"])
        self.assertEqual(self.g.claim_delivery(r), r)
        claim = json.loads(self.g.delivery_claim(r))
        self.assertEqual(claim["asset_id"], 1)
        self.assertEqual(claim["content_sha256"], DIGEST1)
        with self.assertRaisesRegex(UserError, "already claimed"):
            self.g.claim_delivery(r)
        v = json.loads(self.g.verify_receipt(r, A, "c" * 64))
        self.assertFalse(v["valid"])
        self.assertTrue(v["claimed"])
        self.assertFalse(v["checks"]["not_yet_claimed"])
        self.assertEqual(json.loads(self.g.stats())["claims"], 1)

    def test_claim_wrong_actor_and_dead_grant(self):
        ga = self.issue()
        self.actor(A)
        r = self.g.consume_access(ga, "c" * 64)
        self.actor(B)
        with self.assertRaisesRegex(UserError, "requester only"):
            self.g.claim_delivery(r)
        self.actor(OWNER)
        self.g.revoke_grant(ga)
        self.actor(A)
        with self.assertRaisesRegex(UserError, "grant not live"):
            self.g.claim_delivery(r)
        self.assertEqual(self.g.delivery_claim(r), "")

    def test_claim_asset_isolation(self):
        g1 = self.issue(1)
        g2 = self.issue(4)  # asset 2
        self.actor(A)
        r1 = self.g.consume_access(g1, "1" * 64)
        r2 = self.g.consume_access(g2, "2" * 64)
        self.g.claim_delivery(r1)
        # Asset-2 receipt is unaffected by the asset-1 claim.
        self.assertTrue(json.loads(self.g.verify_receipt(r2, A, "2" * 64))["valid"])
        self.g.claim_delivery(r2)
        self.assertEqual(json.loads(self.g.delivery_claim(r2))["content_sha256"], DIGEST2)

    # ---- V3: live-negative scenarios at unit level ----

    def test_quota_race_last_unit(self):
        ga = self.issue(uses=1)
        self.actor(A)
        self.g.consume_access(ga, "1" * 64)  # wins the last unit
        with self.assertRaisesRegex(UserError, "quota exhausted"):
            self.g.consume_access(ga, "2" * 64)  # racing second consume loses
        self.assertEqual(self.status(ga)["state"], "EXHAUSTED")

    def test_expired_and_revoked_simultaneously(self):
        ga = self.issue(ttl=60, uses=2)
        self.actor(A)
        r = self.g.consume_access(ga, "1" * 64)
        self.actor(OWNER)
        self.g.revoke_grant(ga)
        self.clock = 5000  # now both revoked AND past expiry
        self.assertEqual(self.status(ga)["state"], "REVOKED")  # precedence holds
        self.assertFalse(self.g.can_deliver(r, A))
        self.actor(A)
        with self.assertRaisesRegex(UserError, "grant not live"):
            self.g.consume_access(ga, "2" * 64)
        with self.assertRaisesRegex(UserError, "grant not live"):
            self.g.claim_delivery(r)
        with self.assertRaisesRegex(UserError, "already revoked"):
            self.g.expire_grant(ga)


if __name__ == "__main__":
    unittest.main()
