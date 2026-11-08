"""Verify the official ContextOctopus identity handoff on this private Instance.

The official plane signs a one-time ``ih1.`` token with Ed25519 after the
person signs in there.  The token is bound to this Instance (id and public
key thumbprint), to this Instance's callback origin and to the nonce of the
login flow this Instance started.  It carries the person's upstream identity
(issuer and subject) which Account maps to a local member.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import urlsplit

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

HANDOFF_SCHEMA = "contextoctopus.identity-handoff/1"
HANDOFF_AUDIENCE = "contextoctopus.instance.identity-handoff"
HANDOFF_TTL_MS = 90_000
_FIELDS = (
    "account_id", "audience", "callback_origin", "display_name", "email",
    "expires_at", "identity_issuer", "identity_subject", "instance_id",
    "instance_public_key_thumbprint", "issued_at", "issuer", "key_id", "nonce", "schema",
)


class HandoffError(ValueError):
    """The handoff token is not acceptable for this login flow."""


@dataclass(frozen=True, slots=True)
class VerifiedIdentity:
    issuer: str
    subject: str
    email: str
    display_name: str


@dataclass(frozen=True, slots=True)
class HandoffExpectation:
    issuer: str
    instance_id: str
    instance_public_key_thumbprint: str
    callback_origin: str
    nonce: str


def origin_of(value: str, *, allow_loopback_http: bool = False) -> str:
    """Return the canonical origin of an origin-only URL or raise ``ValueError``."""

    parts = urlsplit(str(value or ""))
    host = parts.hostname or ""
    loopback = host in {"localhost", "127.0.0.1", "::1"}
    if (not host or parts.username or parts.password or parts.path not in {"", "/"}
            or parts.query or parts.fragment
            or not (parts.scheme == "https"
                    or (allow_loopback_http and loopback and parts.scheme == "http"))):
        raise ValueError("origin is invalid")
    port = parts.port
    default = 443 if parts.scheme == "https" else 80
    netloc = host if ":" not in host else f"[{host}]"
    if port is not None and port != default:
        netloc = f"{netloc}:{port}"
    return f"{parts.scheme}://{netloc}"


def _b64url_decode(value: str) -> bytes:
    if not re.fullmatch(r"[A-Za-z0-9_-]*", value):
        raise HandoffError("identity handoff encoding is invalid")
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _b64url_encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def canonical_json(value: object) -> str:
    """Match the official signer's key-sorted, whitespace-free JSON."""

    if isinstance(value, dict):
        items = sorted(value.items(), key=lambda item: item[0])
        return "{" + ",".join(
            f"{json.dumps(key, ensure_ascii=False)}:{canonical_json(item)}" for key, item in items
        ) + "}"
    if isinstance(value, list):
        return "[" + ",".join(canonical_json(item) for item in value) + "]"
    return json.dumps(value, ensure_ascii=False)


def _timestamp_ms(value: str) -> int:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise HandoffError("identity handoff time is invalid") from error
    if parsed.tzinfo is None:
        raise HandoffError("identity handoff time is invalid")
    return int(parsed.timestamp() * 1000)


def _payload(encoded: str) -> dict:
    try:
        parsed = json.loads(_b64url_decode(encoded).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise HandoffError("identity handoff payload is invalid") from error
    if not isinstance(parsed, dict):
        raise HandoffError("identity handoff payload must be an object")
    if sorted(parsed) != list(_FIELDS) or any(not isinstance(parsed[key], str) for key in _FIELDS):
        raise HandoffError("identity handoff payload has invalid fields")
    if (parsed["schema"] != HANDOFF_SCHEMA or parsed["audience"] != HANDOFF_AUDIENCE
            or not re.fullmatch(r"[a-f0-9]{16,64}", parsed["key_id"])
            or not re.fullmatch(r"[a-f0-9]{64}", parsed["instance_public_key_thumbprint"])
            or not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", parsed["nonce"])):
        raise HandoffError("identity handoff payload has invalid fields")
    _timestamp_ms(parsed["issued_at"])
    _timestamp_ms(parsed["expires_at"])
    if _b64url_encode(canonical_json(parsed).encode("utf-8")) != encoded:
        raise HandoffError("identity handoff payload is not canonical")
    return parsed


def load_verification_key(public_key_pem: str) -> Ed25519PublicKey:
    try:
        key = serialization.load_pem_public_key(public_key_pem.encode("utf-8"))
    except (ValueError, TypeError) as error:
        raise ValueError("identity handoff verification key is invalid") from error
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError("identity handoff verification key must be an Ed25519 key")
    return key


def key_id(key: Ed25519PublicKey) -> str:
    der = key.public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return hashlib.sha256(der).hexdigest()[:24]


def verify_identity_handoff(
    token: str,
    key: Ed25519PublicKey,
    expected: HandoffExpectation,
    *,
    now_ms: int,
) -> VerifiedIdentity:
    parts = str(token or "").split(".")
    if len(parts) != 3 or parts[0] != "ih1":
        raise HandoffError("identity handoff token is invalid")
    payload = _payload(parts[1])
    try:
        signature = _b64url_decode(parts[2])
        if payload["key_id"] != key_id(key):
            raise InvalidSignature()
        key.verify(signature, parts[1].encode("ascii"))
    except (InvalidSignature, ValueError) as error:
        raise HandoffError("identity handoff signature is invalid") from error
    issued = _timestamp_ms(payload["issued_at"])
    expires = _timestamp_ms(payload["expires_at"])
    try:
        issuer = origin_of(expected.issuer)
        callback = origin_of(expected.callback_origin, allow_loopback_http=True)
    except ValueError as error:
        raise HandoffError("identity handoff binding is invalid") from error
    if (payload["issuer"] != issuer
            or payload["instance_id"] != expected.instance_id
            or payload["instance_public_key_thumbprint"] != expected.instance_public_key_thumbprint
            or payload["callback_origin"] != callback
            or payload["nonce"] != expected.nonce
            or issued > now_ms + 30_000
            or expires <= now_ms
            or expires - issued != HANDOFF_TTL_MS):
        raise HandoffError("identity handoff binding is invalid")
    return VerifiedIdentity(
        issuer=payload["identity_issuer"],
        subject=payload["identity_subject"],
        email=payload["email"],
        display_name=payload["display_name"],
    )


__all__ = [
    "HANDOFF_AUDIENCE", "HANDOFF_SCHEMA", "HandoffError", "HandoffExpectation",
    "VerifiedIdentity", "canonical_json", "key_id", "load_verification_key",
    "origin_of", "verify_identity_handoff",
]
