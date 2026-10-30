"""Verification for the private Panel -> Account identity handoff.

WorkOS credentials terminate at Panel.  Account accepts only a short-lived,
HMAC-bound projection over the private service network and remains the sole
authority for local membership, roles, permissions and OC sessions.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import time
from dataclasses import dataclass, field
from typing import Any


_NONCE = re.compile(r"^[A-Za-z0-9_-]{32,128}$")
_MAX_CLOCK_SKEW_SECONDS = 90
_MAX_NONCES = 4096


def canonical_identity_assertion(value: dict[str, Any]) -> bytes:
    fields = (
        "v1",
        str(value.get("issuer") or ""),
        str(value.get("subject") or ""),
        str(value.get("email") or "").strip().lower(),
        str(value.get("display_name") or ""),
        str(value.get("issued_at") or ""),
        str(value.get("nonce") or ""),
    )
    if any("\n" in field or "\r" in field for field in fields):
        raise ValueError("invalid_identity_assertion")
    return "\n".join(fields).encode("utf-8")


@dataclass(slots=True)
class IdentityAssertionVerifier:
    secret: str
    issuer: str
    clock: Any = time.time
    seen: dict[str, int] = field(default_factory=dict)

    def verify(self, value: dict[str, Any]) -> dict[str, str]:
        if len(self.secret.encode("utf-8")) < 32:
            raise RuntimeError("identity_assertion_not_configured")
        expected_issuer = self.issuer.rstrip("/")
        issuer = str(value.get("issuer") or "").rstrip("/")
        subject = str(value.get("subject") or "").strip()
        email = str(value.get("email") or "").strip().lower()
        display_name = str(value.get("display_name") or "").strip()[:80]
        nonce = str(value.get("nonce") or "")
        signature = str(value.get("signature") or "")
        try:
            raw_issued_at = value.get("issued_at")
            if raw_issued_at is None:
                raise ValueError
            issued_at = int(raw_issued_at)
        except (TypeError, ValueError):
            raise ValueError("invalid_identity_assertion") from None
        now = int(self.clock())
        if (issuer != expected_issuer or not subject or len(subject) > 255
                or len(email) > 254 or email.count("@") != 1
                or not _NONCE.fullmatch(nonce)
                or abs(now - issued_at) > _MAX_CLOCK_SKEW_SECONDS):
            raise ValueError("invalid_identity_assertion")
        payload = {
            "issuer": issuer,
            "subject": subject,
            "email": email,
            "display_name": display_name,
            "issued_at": issued_at,
            "nonce": nonce,
        }
        expected = hmac.new(
            self.secret.encode("utf-8"),
            canonical_identity_assertion(payload),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(signature, expected):
            raise ValueError("invalid_identity_assertion")
        self.seen = {
            key: expiry for key, expiry in self.seen.items() if expiry >= now
        }
        if nonce in self.seen:
            raise ValueError("identity_assertion_replayed")
        if len(self.seen) >= _MAX_NONCES:
            self.seen.clear()
        self.seen[nonce] = now + _MAX_CLOCK_SKEW_SECONDS
        return {
            "issuer": issuer,
            "subject": subject,
            "email": email,
            "display_name": display_name,
        }


__all__ = ["IdentityAssertionVerifier", "canonical_identity_assertion"]
