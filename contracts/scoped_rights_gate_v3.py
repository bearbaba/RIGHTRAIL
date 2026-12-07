# v0.2.16
# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""RIGHTRAIL V3 scoped gate: V2 grant lifecycle plus terminal expiry finalization,
a derived lifecycle status view, and single-call receipt verification.

Anchored to the existing RightsRail AI-permit contract (unchanged). V3 keeps every
V2 invariant (owner-only permit-anchored issuance, one grant per request, bounded
TTL/quota, atomic challenge-bound consumption, selective revocation, live-permit
recheck on every consume/deliver) and adds:
  * expire_grant: permissionless, irreversible on-chain finalization of a grant
    whose TTL has passed (audit-grade terminal state, not just a clock check);
  * grant_status: one deterministic lifecycle view (ACTIVE / EXHAUSTED / EXPIRED /
    REVOKED / PERMIT_LOST) with remaining quota and seconds;
  * verify_receipt: one structured verification call for delivery backends,
    binding receipt -> grant -> asset -> digest -> policy version -> live permit;
  * claim_delivery: on-chain one-time delivery claim replacing the V2 Redis
    SET NX assumption — the chain itself is the atomic claim store, a second
    claim for the same receipt is rejected on-chain;
  * transaction-time clock (deterministic across validators) instead of wall time.
No funds are held; no second AI adjudication is introduced.
"""
from genlayer import *
import json
import re


def require(ok: bool, reason: str):
    if not ok:
        raise gl.vm.UserError(reason)


def encode(value: dict) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _now() -> int:
    # Transaction time: identical for every validator executing this call.
    raw = gl.message_raw["datetime"]
    from datetime import datetime, timezone
    if isinstance(raw, str):
        return int(datetime.fromisoformat(raw.replace("Z", "+00:00")).timestamp())
    return int(raw.timestamp()) if hasattr(raw, "timestamp") else int(raw)


class ScopedRightsGateV3(gl.Contract):
    rights_address: Address
    grant_count: u256
    receipt_count: u256
    expired_count: u256
    claim_count: u256
    grants: TreeMap[u256, str]
    receipts: TreeMap[u256, str]
    claims: TreeMap[u256, str]
    by_request: TreeMap[u256, u256]
    by_challenge: TreeMap[str, u256]

    def __init__(self, rights_contract: str):
        self.rights_address = Address(rights_contract)
        self.grant_count = u256(0)
        self.receipt_count = u256(0)
        self.expired_count = u256(0)
        self.claim_count = u256(0)

    # ---------- internals ----------

    def _rights(self):
        return gl.get_contract_at(self.rights_address).view()

    def _grant(self, grant_id: int) -> dict:
        require(0 < grant_id <= int(self.grant_count), "grant not found")
        return json.loads(self.grants[u256(grant_id)])

    def _receipt(self, receipt_id: int) -> dict:
        require(0 < receipt_id <= int(self.receipt_count), "receipt not found")
        return json.loads(self.receipts[u256(receipt_id)])

    def _permit_live(self, grant: dict) -> bool:
        return bool(self._rights().permit_status(grant["request_id"], grant["actor"]))

    def _expired_by_clock(self, grant: dict) -> bool:
        return _now() >= grant["expires_at"]

    def _live(self, grant: dict) -> bool:
        return (not grant["revoked"] and not grant["expired_finalized"]
                and not self._expired_by_clock(grant) and self._permit_live(grant))

    def _state(self, grant: dict) -> str:
        # Terminal states first; precedence is part of the V3 contract surface.
        if grant["revoked"]:
            return "REVOKED"
        if grant["expired_finalized"] or self._expired_by_clock(grant):
            return "EXPIRED"
        if grant["used"] >= grant["max_uses"]:
            return "EXHAUSTED"
        if not self._permit_live(grant):
            return "PERMIT_LOST"
        return "ACTIVE"

    # ---------- writes ----------

    @gl.public.write
    def issue_grant(self, request_id: int, ttl_seconds: int, max_uses: int) -> int:
        require(request_id > 0, "invalid request")
        require(60 <= ttl_seconds <= 2592000, "ttl outside 60s-30d")
        require(1 <= max_uses <= 100, "uses outside 1-100")
        require(self.by_request.get(u256(request_id), u256(0)) == u256(0), "request already used")
        rights = self._rights()
        req = json.loads(rights.get_request(request_id))
        asset = json.loads(rights.get_asset(req["asset_id"]))
        owner = gl.message.sender_address.as_hex.lower()
        require(asset["owner"] == owner, "asset owner only")
        require(bool(rights.permit_status(request_id, req["requester"])), "no live AI permit")
        self.grant_count += u256(1)
        grant_id = int(self.grant_count)
        issued = _now()
        grant = {"id": grant_id, "request_id": request_id, "asset_id": req["asset_id"],
                 "policy_version": req["policy_version"], "content_sha256": asset["content_sha256"],
                 "owner": owner, "actor": req["requester"], "usage": req["usage"],
                 "attribution": req["attribution"], "issued_at": issued,
                 "expires_at": issued + ttl_seconds, "max_uses": max_uses,
                 "used": 0, "revoked": False, "revoked_at": 0,
                 "expired_finalized": False, "expired_at": 0}
        self.grants[u256(grant_id)] = encode(grant)
        self.by_request[u256(request_id)] = u256(grant_id)
        return grant_id

    @gl.public.write
    def revoke_grant(self, grant_id: int) -> None:
        grant = self._grant(grant_id)
        require(grant["owner"] == gl.message.sender_address.as_hex.lower(), "asset owner only")
        require(not grant["revoked"], "already revoked")
        require(not grant["expired_finalized"], "already expired")
        grant["revoked"] = True
        grant["revoked_at"] = _now()
        self.grants[u256(grant_id)] = encode(grant)

    @gl.public.write
    def expire_grant(self, grant_id: int) -> bool:
        """Permissionless terminal transition: record on-chain that the TTL passed.

        Anyone may finalize; the transition is irreversible and afterwards the
        grant can never consume or deliver again, independent of later reads.
        """
        grant = self._grant(grant_id)
        require(not grant["revoked"], "already revoked")
        require(not grant["expired_finalized"], "already expired")
        require(self._expired_by_clock(grant), "not yet expired")
        grant["expired_finalized"] = True
        grant["expired_at"] = _now()
        self.grants[u256(grant_id)] = encode(grant)
        self.expired_count += u256(1)
        return True

    @gl.public.write
    def consume_access(self, grant_id: int, challenge_sha256: str) -> int:
        grant = self._grant(grant_id)
        actor = gl.message.sender_address.as_hex.lower()
        require(actor == grant["actor"], "requester only")
        require(bool(re.fullmatch(r"[0-9a-f]{64}", challenge_sha256)), "invalid challenge digest")
        require(self._live(grant), "grant not live")
        require(grant["used"] < grant["max_uses"], "quota exhausted")
        require(self.by_challenge.get(challenge_sha256, u256(0)) == u256(0), "challenge consumed")
        self.receipt_count += u256(1)
        receipt_id = int(self.receipt_count)
        grant["used"] += 1
        self.grants[u256(grant_id)] = encode(grant)
        self.receipts[u256(receipt_id)] = encode({
            "id": receipt_id, "grant_id": grant_id, "actor": actor,
            "asset_id": grant["asset_id"], "policy_version": grant["policy_version"],
            "content_sha256": grant["content_sha256"], "challenge_sha256": challenge_sha256,
            "consumed_at": _now(), "use_number": grant["used"]})
        self.by_challenge[challenge_sha256] = u256(receipt_id)
        return receipt_id

    @gl.public.write
    def claim_delivery(self, receipt_id: int) -> int:
        """On-chain one-time delivery claim (replaces the V2 Redis SET NX).

        The delivery backend calls this before serving bytes; the first claim
        wins atomically on-chain and every later claim for the same receipt is
        rejected, with no off-chain retention assumption. The claim binds the
        receipt's asset and content digest at claim time.
        """
        receipt = self._receipt(receipt_id)
        actor = gl.message.sender_address.as_hex.lower()
        require(actor == receipt["actor"], "requester only")
        require(self.claims.get(u256(receipt_id), "") == "", "delivery already claimed")
        grant = self._grant(receipt["grant_id"])
        require(self._live(grant), "grant not live")
        self.claim_count += u256(1)
        self.claims[u256(receipt_id)] = encode({
            "receipt_id": receipt_id, "grant_id": receipt["grant_id"], "actor": actor,
            "asset_id": receipt["asset_id"], "content_sha256": receipt["content_sha256"],
            "claimed_at": _now()})
        return receipt_id

    # ---------- views ----------

    @gl.public.view
    def get_grant(self, grant_id: int) -> str:
        return encode(self._grant(grant_id))

    @gl.public.view
    def grant_for_request(self, request_id: int) -> int:
        return int(self.by_request.get(u256(request_id), u256(0)))

    @gl.public.view
    def get_receipt(self, receipt_id: int) -> str:
        return encode(self._receipt(receipt_id))

    @gl.public.view
    def receipt_for_challenge(self, challenge_sha256: str) -> int:
        return int(self.by_challenge.get(challenge_sha256, u256(0)))

    @gl.public.view
    def can_consume(self, grant_id: int, actor: str) -> bool:
        grant = self._grant(grant_id)
        return (grant["actor"] == Address(actor).as_hex.lower()
                and grant["used"] < grant["max_uses"] and self._live(grant))

    @gl.public.view
    def can_deliver(self, receipt_id: int, actor: str) -> bool:
        receipt = self._receipt(receipt_id)
        grant = self._grant(receipt["grant_id"])
        return receipt["actor"] == Address(actor).as_hex.lower() and self._live(grant)

    @gl.public.view
    def grant_status(self, grant_id: int) -> str:
        grant = self._grant(grant_id)
        now_ts = _now()
        return encode({
            "id": grant["id"], "state": self._state(grant),
            "asset_id": grant["asset_id"], "request_id": grant["request_id"],
            "policy_version": grant["policy_version"], "actor": grant["actor"],
            "used": grant["used"], "max_uses": grant["max_uses"],
            "remaining": max(0, grant["max_uses"] - grant["used"]),
            "issued_at": grant["issued_at"], "expires_at": grant["expires_at"],
            "seconds_remaining": max(0, grant["expires_at"] - now_ts),
            "revoked": grant["revoked"], "expired_finalized": grant["expired_finalized"],
            "permit_live": self._permit_live(grant)})

    @gl.public.view
    def verify_receipt(self, receipt_id: int, actor: str, challenge_sha256: str) -> str:
        """Single-call delivery verification for backends.

        valid is true only when every binding holds: the receipt belongs to the
        actor and challenge presented, its asset/digest/policy still match the
        grant it was minted from, the use number is within quota, and the grant
        is live right now (not revoked, not expired, AI permit still current).
        """
        receipt = self._receipt(receipt_id)
        grant = self._grant(receipt["grant_id"])
        checks = {
            "actor_match": receipt["actor"] == Address(actor).as_hex.lower(),
            "challenge_match": receipt["challenge_sha256"] == challenge_sha256,
            "asset_match": receipt["asset_id"] == grant["asset_id"],
            "digest_match": receipt["content_sha256"] == grant["content_sha256"],
            "policy_match": receipt["policy_version"] == grant["policy_version"],
            "use_within_quota": 1 <= receipt["use_number"] <= grant["max_uses"],
            "grant_live": self._live(grant),
            "not_yet_claimed": self.claims.get(u256(receipt_id), "") == "",
        }
        return encode({
            "receipt_id": receipt["id"], "grant_id": grant["id"],
            "asset_id": receipt["asset_id"], "valid": all(checks.values()),
            "checks": checks, "grant_state": self._state(grant),
            "claimed": not checks["not_yet_claimed"],
            "use_number": receipt["use_number"], "max_uses": grant["max_uses"],
            "content_sha256": receipt["content_sha256"]})

    @gl.public.view
    def delivery_claim(self, receipt_id: int) -> str:
        return self.claims.get(u256(receipt_id), "")

    @gl.public.view
    def stats(self) -> str:
        return encode({"grants": int(self.grant_count), "receipts": int(self.receipt_count),
                       "expired": int(self.expired_count), "claims": int(self.claim_count),
                       "rights_address": self.rights_address.as_hex.lower()})
