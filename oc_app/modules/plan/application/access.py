"""Verify a cached official lease and project only local Plan decisions.

No business request contacts the official service. Invalid, missing, or expired
paid evidence falls back to Free while keeping the private Instance usable.

A released product is built protected (``deployment.native.protect``).  In
that build the Plan is always enforced and a paid lease counts only when it is
signed by an official key pinned in this module: neither the process
environment nor the activation cache — both writable by whoever runs the
Instance — can switch enforcement off or introduce a signing key.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import json
import os
import stat
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from ..domain import PlanDecision

#: ``True`` only in a protected product; the build rewrites this exact line.
_PROTECTED_BUILD = False  # stamped by deployment.native.protect

#: Official activation signing keys a protected product trusts: key ID (the
#: first 24 hex digits of the SHA-256 of the DER public key) to the raw
#: Ed25519 public key, base64.  The private halves exist only in the official
#: service.  ``deployment/native/protect.py pin`` prints an entry; to rotate,
#: add the new key here one release before the official service signs with it.
_PINNED_ACTIVATION_KEYS: dict[str, str] = {
    # activation-v1, created 2026-11-09
    "bd0ee836abfa2dc611bbae67": "4ICvgCqBruQDcfad3DVOMQmCi5GAXEhXov2t7GsczUc=",
}


def _pinned_keys() -> dict[str, Ed25519PublicKey]:
    """The pinned keys; an entry whose ID is not its key's is never trusted."""
    keys: dict[str, Ed25519PublicKey] = {}
    for key_id, encoded in _PINNED_ACTIVATION_KEYS.items():
        try:
            key = Ed25519PublicKey.from_public_bytes(base64.b64decode(encoded, validate=True))
        except ValueError:
            continue
        der = key.public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        if hashlib.sha256(der).hexdigest()[:24] == key_id:
            keys[key_id] = key
    return keys


def _b64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _decode(value: str) -> bytes:
    if not value or any(
        character not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-"
        for character in value
    ):
        raise ValueError("invalid base64url")
    decoded = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    if _b64url(decoded) != value:
        raise ValueError("non-canonical base64url")
    return decoded


def _instant(value: str) -> datetime.datetime:
    parsed = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp must have a timezone")
    return parsed.astimezone(datetime.UTC)


def _canonical(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    ).encode("utf-8")


class PlanAccess:
    """Local, fail-closed capability projection for one private Instance."""

    def __init__(
        self,
        cache_path: Path | None,
        *,
        enforced: bool,
        official_home: str | None = None,
        instance_id: str | None = None,
        public_key_thumbprint: str | None = None,
        binding_path: Path | None = None,
        trusted_keys: dict[str, Ed25519PublicKey] | None = None,
        clock: Callable[[], datetime.datetime] = lambda: datetime.datetime.now(datetime.UTC),
    ) -> None:
        self.cache_path = cache_path
        # ``trusted_keys`` set: only those keys verify a lease.  Unset (a
        # development checkout): the keys the official Home delivered with it.
        self.enforced = enforced or _PROTECTED_BUILD
        self.trusted_keys = _pinned_keys() if _PROTECTED_BUILD else trusted_keys
        self.official_home = official_home
        self.instance_id = instance_id
        self.public_key_thumbprint = public_key_thumbprint
        self.binding_path = binding_path
        self.clock = clock

    @classmethod
    def from_environment(cls) -> "PlanAccess":
        enforced = os.environ.get("OC_PLAN_ENFORCED") == "1"
        raw_path = os.environ.get("OC_ACTIVATION_CACHE_FILE", "").strip()
        raw_config_root = os.environ.get("CONTEXTOCTOPUS_CONFIG_ROOT", "").strip()
        config_root = Path(raw_config_root) if raw_config_root else None
        return cls(
            Path(raw_path) if raw_path else (
                config_root / "activation-cache.json" if config_root else None
            ),
            enforced=enforced,
            official_home=os.environ.get("OC_OFFICIAL_HOME", "").strip() or None,
            instance_id=os.environ.get("OC_INSTANCE_ID", "").strip() or None,
            public_key_thumbprint=(
                os.environ.get("OC_INSTANCE_KEY_THUMBPRINT", "").strip() or None
            ),
            binding_path=config_root / "official-binding.json" if config_root else None,
        )

    def decision(self, capability: str) -> dict[str, Any]:
        if not capability or len(capability) > 128:
            return PlanDecision(False, capability, "free", "needs_attention", "invalid-capability").view()
        if not self.enforced:
            return PlanDecision(True, capability, "unmanaged", "unmanaged", "plan-enforcement-disabled").view()
        projection = self._projection()
        allowed = capability in projection["capabilities"]
        return PlanDecision(
            allowed,
            capability,
            projection["plan_id"],
            projection["state"],
            "capability-granted" if allowed else projection["reason"],
            projection.get("expires_at"),
            projection.get("offline_grace_until"),
        ).view()

    def status(self) -> dict[str, Any]:
        projection = self._projection() if self.enforced else {
            "plan_id": "unmanaged", "state": "unmanaged",
            "reason": "plan-enforcement-disabled", "capabilities": [],
        }
        return {key: value for key, value in projection.items() if key != "capabilities"}

    def _projection(self) -> dict[str, Any]:
        try:
            return self._verified_projection()
        except Exception:
            return {
                "plan_id": "free", "state": "needs_attention",
                "reason": "activation-evidence-invalid", "capabilities": [],
            }

    def _verified_projection(self) -> dict[str, Any]:
        if not self.cache_path:
            raise ValueError("Plan verification binding is incomplete")
        official_home, instance_id, public_key_thumbprint = self._binding()
        document = self._private_json(self.cache_path, "activation cache")
        fields = {
            "schema", "official_home", "instance_id", "public_key_thumbprint", "plan_id",
            "catalog_version", "activation_token", "verification_keys", "refreshed_at",
        }
        if not isinstance(document, dict) or set(document) != fields \
                or document.get("schema") != "contextoctopus.activation-cache/1" \
                or document.get("official_home") != official_home \
                or document.get("instance_id") != instance_id \
                or document.get("public_key_thumbprint") != public_key_thumbprint \
                or document.get("plan_id") not in {"free", "personal_pro", "enterprise"} \
                or not isinstance(document.get("catalog_version"), int):
            raise ValueError("activation cache binding is invalid")
        if document["plan_id"] == "free":
            if document["activation_token"] is not None:
                raise ValueError("Free cache contains a lease")
            return {
                "plan_id": "free", "state": "free", "reason": "free-plan",
                "capabilities": [], "refreshed_at": document["refreshed_at"],
            }
        return self._verify_paid(
            document,
            official_home=official_home,
            instance_id=instance_id,
            public_key_thumbprint=public_key_thumbprint,
        )

    @staticmethod
    def _private_json(path: Path, label: str) -> Any:
        if os.name == "nt":
            from storage.providers.local.windows_files import inspect_windows_file

            before = inspect_windows_file(path)
            descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0))
            try:
                opened = os.fstat(descriptor)
                identity = (before.st_dev, before.st_ino)
                if (not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1
                        or (opened.st_dev, opened.st_ino) != identity):
                    raise ValueError(f"{label} is not private")
                if opened.st_size > 32 * 1024:
                    raise ValueError(f"{label} is too large")
                with os.fdopen(descriptor, "r", encoding="utf-8", closefd=False) as stream:
                    loaded = json.load(stream)
                current = inspect_windows_file(path)
                if (current.st_dev, current.st_ino) != identity:
                    raise ValueError(f"{label} changed while reading")
                return loaded
            finally:
                os.close(descriptor)
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_nlink != 1 \
                or stat.S_IMODE(info.st_mode) & 0o077:
            raise ValueError(f"{label} is not private")
        if info.st_size > 32 * 1024:
            raise ValueError(f"{label} is too large")
        return json.loads(path.read_text(encoding="utf-8"))

    def _binding(self) -> tuple[str, str, str]:
        if self.official_home and self.instance_id and self.public_key_thumbprint:
            return self.official_home, self.instance_id, self.public_key_thumbprint
        if any((self.official_home, self.instance_id, self.public_key_thumbprint)) \
                or self.binding_path is None:
            raise ValueError("Plan verification binding is incomplete")
        document = self._private_json(self.binding_path, "official binding")
        fields = {
            "schema", "official_home", "instance_id", "public_key_thumbprint",
            "plan_id", "account", "claimed_at",
        }
        if not isinstance(document, dict) or set(document) != fields \
                or document.get("schema") != "contextoctopus.official-binding/1" \
                or document.get("plan_id") != "free" \
                or not isinstance(document.get("official_home"), str) \
                or not isinstance(document.get("instance_id"), str) \
                or not isinstance(document.get("public_key_thumbprint"), str) \
                or len(document["public_key_thumbprint"]) != 64 \
                or any(character not in "0123456789abcdef" for character in document["public_key_thumbprint"]):
            raise ValueError("official binding is invalid")
        parsed = urlparse(document["official_home"])
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password \
                or parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
            raise ValueError("official binding origin is invalid")
        return (
            document["official_home"].rstrip("/"),
            document["instance_id"],
            document["public_key_thumbprint"],
        )

    def _verify_paid(
        self,
        document: dict[str, Any],
        *,
        official_home: str,
        instance_id: str,
        public_key_thumbprint: str,
    ) -> dict[str, Any]:
        keys: dict[str, Ed25519PublicKey] = {}
        raw_keys = document.get("verification_keys")
        if not isinstance(raw_keys, list) or not 1 <= len(raw_keys) <= 4:
            raise ValueError("activation keys are invalid")
        for item in () if self.trusted_keys is not None else raw_keys:
            if not isinstance(item, dict) or set(item) != {"key_id", "public_key_pem"}:
                raise ValueError("activation key is invalid")
            key = serialization.load_pem_public_key(item["public_key_pem"].encode())
            if not isinstance(key, Ed25519PublicKey):
                raise ValueError("activation key is not Ed25519")
            der = key.public_bytes(
                serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo,
            )
            if hashlib.sha256(der).hexdigest()[:24] != item["key_id"]:
                raise ValueError("activation key ID is invalid")
            keys[item["key_id"]] = key
        token = document.get("activation_token")
        if not isinstance(token, str) or len(token) > 16_384:
            raise ValueError("activation lease is missing")
        parts = token.split(".")
        if len(parts) != 3 or parts[0] != "act1":
            raise ValueError("activation lease format is invalid")
        payload = json.loads(_decode(parts[1]))
        fields = {
            "schema", "audience", "issuer", "lease_id", "key_id", "account_id",
            "instance_id", "public_key_thumbprint", "plan_id", "catalog_version",
            "capabilities", "issued_at", "not_before", "expires_at", "offline_grace_until",
        }
        if not isinstance(payload, dict) or set(payload) != fields \
                or payload.get("schema") != "contextoctopus.activation/1" \
                or payload.get("audience") != "contextoctopus.instance.activation" \
                or payload.get("issuer") != official_home \
                or payload.get("instance_id") != instance_id \
                or payload.get("public_key_thumbprint") != public_key_thumbprint \
                or payload.get("plan_id") != document["plan_id"] \
                or payload.get("catalog_version") != document["catalog_version"] \
                or not isinstance(payload.get("lease_id"), str) or not payload["lease_id"] \
                or not isinstance(payload.get("key_id"), str) \
                or not isinstance(payload.get("account_id"), str) or not payload["account_id"] \
                or not isinstance(payload.get("capabilities"), list) \
                or not all(isinstance(item, str) and len(item) <= 128 for item in payload["capabilities"]) \
                or len(set(payload["capabilities"])) != len(payload["capabilities"]):
            raise ValueError("activation lease binding is invalid")
        if _b64url(_canonical(payload)) != parts[1]:
            raise ValueError("activation lease is not canonical")
        key = (keys if self.trusted_keys is None else self.trusted_keys).get(payload["key_id"])
        if key is None:
            raise ValueError("activation lease key is not trusted")
        key.verify(_decode(parts[2]), parts[1].encode("ascii"))
        now = self.clock().astimezone(datetime.UTC)
        issued_at = _instant(payload["issued_at"])
        not_before = _instant(payload["not_before"])
        expires_at = _instant(payload["expires_at"])
        grace = _instant(payload["offline_grace_until"])
        if not_before > issued_at or issued_at >= expires_at or expires_at >= grace \
                or now < not_before:
            raise ValueError("activation lease time window is invalid")
        if now > grace:
            return {
                "plan_id": "free", "state": "needs_attention",
                "reason": "activation-expired", "capabilities": [],
                "expires_at": payload["expires_at"],
                "offline_grace_until": payload["offline_grace_until"],
            }
        return {
            "plan_id": payload["plan_id"],
            "state": "offline_grace" if now > expires_at else "active",
            "reason": "lease-valid",
            "capabilities": payload["capabilities"],
            "expires_at": payload["expires_at"],
            "offline_grace_until": payload["offline_grace_until"],
        }


__all__ = ["PlanAccess", "PlanDecision"]
