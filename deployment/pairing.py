"""Pair one ready private Instance with official Home using proof of possession."""

from __future__ import annotations

import base64
import datetime
import hashlib
import json
import os
import re
import secrets
import stat
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from deployment import portable
from deployment.instance import STATUS_SCHEMA, inspect_instance

PAIRING_SCHEMA = "contextoctopus.instance-pairing/1"
BINDING_SCHEMA = "contextoctopus.official-binding/1"
ACTIVATION_CACHE_SCHEMA = "contextoctopus.activation-cache/1"
KEY_FILE = "official-instance-key.pem"
CLAIM_FILE = "official-claim.json"
BINDING_FILE = "official-binding.json"
ACTIVATION_CACHE_FILE = "activation-cache.json"
_MAX_RESPONSE_BYTES = 32 * 1024
_OPAQUE_ID = re.compile(r"[A-Za-z0-9_-]{8,96}")
_HUMAN_CODE = re.compile(r"[2-9A-HJ-NP-Z]{4}-[2-9A-HJ-NP-Z]{4}")

Post = Callable[[str, dict[str, Any]], dict[str, Any]]


class PairingError(RuntimeError):
    """Pairing cannot continue without weakening identity or owned-state rules."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, file_pointer, code, message, headers, new_url):
        return None


def _base64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _official_origin(value: str) -> str:
    parsed = urlparse(str(value or ""))
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or parsed.path not in {"", "/"}
    ):
        raise PairingError("official Home must be a credential-free HTTPS origin")
    return f"https://{parsed.netloc}"


def _private_file(path: Path) -> None:
    try:
        info = path.lstat()
    except OSError as error:
        raise PairingError("private pairing state is unavailable") from error
    if not portable.private_file(info):
        raise PairingError("private pairing state ownership or mode is invalid")


def _write_private(path: Path, payload: bytes, *, replace: bool = False) -> None:
    if not path.parent.is_dir() or path.parent.is_symlink():
        raise PairingError("Instance config directory is unavailable")
    if not portable.private_directory(path.parent.lstat()):
        raise PairingError("Instance config directory must be owner-only")
    temporary = path.parent / f".{path.name}.{secrets.token_hex(8)}"
    flags = portable.no_follow(os.O_WRONLY | os.O_CREAT | os.O_EXCL)
    descriptor = os.open(temporary, flags, 0o600)
    try:
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)
    try:
        if not replace and (path.exists() or path.is_symlink()):
            raise PairingError("pairing state already exists")
        os.replace(temporary, path)
        portable.restrict(path, 0o600)
        portable.fsync_directory(path.parent)
    finally:
        if temporary.exists():
            temporary.unlink()


def _write_private_json(path: Path, document: dict[str, Any], *, replace: bool = False) -> None:
    payload = (json.dumps(document, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    _write_private(path, payload, replace=replace)


def ensure_instance_identity(instance_root: Path) -> dict[str, str]:
    """Create or load the Instance Ed25519 identity; the private key never leaves."""
    instance = inspect_instance(instance_root)
    path = instance_root / "config" / KEY_FILE
    if path.exists() or path.is_symlink():
        _private_file(path)
        try:
            key = serialization.load_pem_private_key(path.read_bytes(), password=None)
        except (OSError, ValueError, TypeError) as error:
            raise PairingError("Instance identity key is unreadable") from error
        if not isinstance(key, Ed25519PrivateKey):
            raise PairingError("Instance identity key must be Ed25519")
    else:
        key = Ed25519PrivateKey.generate()
        pem = key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        _write_private(path, pem)
    public_der = key.public_key().public_bytes(
        serialization.Encoding.DER,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    public_pem = key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")
    return {
        "instance_id": instance["instance_id"],
        "public_key_pem": public_pem,
        "public_key_thumbprint": hashlib.sha256(public_der).hexdigest(),
    }


def _key(instance_root: Path) -> Ed25519PrivateKey:
    path = instance_root / "config" / KEY_FILE
    _private_file(path)
    try:
        key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    except (OSError, ValueError, TypeError) as error:
        raise PairingError("Instance identity key is unreadable") from error
    if not isinstance(key, Ed25519PrivateKey):
        raise PairingError("Instance identity key must be Ed25519")
    return key


def _post_json(url: str, body: dict[str, Any]) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        data=json.dumps(body, separators=(",", ":")).encode(),
        headers={"accept": "application/json", "content-type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=15) as response:
            if response.status < 200 or response.status >= 300:
                raise PairingError("official Home rejected the pairing request")
            raw = response.read(_MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as error:
        try:
            raw_error = error.read(_MAX_RESPONSE_BYTES + 1)
            document = json.loads(raw_error) if len(raw_error) <= _MAX_RESPONSE_BYTES else None
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            document = None
        if error.code == 404 and isinstance(document, dict) \
                and document.get("error") == "claim_not_found":
            raise PairingError(
                "Instance claim is expired or unavailable; start pairing again",
            ) from error
        raise PairingError("official Home rejected the pairing request") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise PairingError("official Home is unreachable") from error
    if len(raw) > _MAX_RESPONSE_BYTES:
        raise PairingError("official Home response exceeds the bounded size")
    try:
        document = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise PairingError("official Home response is invalid") from error
    if not isinstance(document, dict):
        raise PairingError("official Home response is invalid")
    return document


def _claim_expiration(claim: dict[str, Any]) -> datetime.datetime:
    try:
        expires_at = datetime.datetime.fromisoformat(
            claim["expires_at"].replace("Z", "+00:00"),
        )
    except (KeyError, ValueError, AttributeError) as error:
        raise PairingError("local Instance claim expiry is invalid") from error
    if expires_at.tzinfo is None:
        raise PairingError("local Instance claim expiry is invalid")
    return expires_at.astimezone(datetime.UTC)


def _remove_expired_claim(path: Path) -> None:
    path.unlink()
    portable.fsync_directory(path.parent)


def _registration_message(challenge: dict[str, Any], metadata: dict[str, Any]) -> bytes:
    return "\n".join((
        "contextoctopus.instance-registration/2",
        challenge["challenge_id"],
        challenge["nonce"],
        challenge["instance_id"],
        challenge["public_key_thumbprint"],
        challenge["expires_at"],
        metadata["instance_name"],
        metadata["placement"],
        metadata["version"] or "",
        metadata["cockpit_path"],
    )).encode()


def _exchange_message(claim_id: str, secret_digest: str, nonce: str, requested_at: str) -> bytes:
    return "\n".join((
        "contextoctopus.instance-claim-exchange/1",
        claim_id,
        secret_digest,
        nonce,
        requested_at,
    )).encode()


def _home_placement(target: str) -> str:
    """Translate the private runtime layout into the official Home contract.

    The private runtime intentionally has only two execution targets.  Home
    distinguishes a server installed by its owner from a future
    provider-managed image, so ``private-cloud`` is the former rather than the
    latter.
    """
    if target == "local":
        return "local"
    if target == "private-cloud":
        return "existing_server"
    raise PairingError("Instance placement is unsupported by official Home")


def _activation_request_message(instance_id: str, thumbprint: str,
                                nonce: str, requested_at: str) -> bytes:
    return "\n".join((
        "contextoctopus.instance-activation-request/1",
        instance_id,
        thumbprint,
        nonce,
        requested_at,
    )).encode()


def _decode_base64url(value: str) -> bytes:
    if not value or not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise PairingError("activation token encoding is invalid")
    try:
        decoded = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    except (ValueError, TypeError) as error:
        raise PairingError("activation token encoding is invalid") from error
    if _base64url(decoded) != value:
        raise PairingError("activation token encoding is invalid")
    return decoded


def _verify_activation_response(response: dict[str, Any], *, binding: dict[str, Any],
                                now: datetime.datetime) -> dict[str, Any]:
    required = {
        "schema", "instance_id", "plan_id", "catalog_version", "activation_token",
        "verification_keys", "refreshed_at",
    }
    if (
        set(response) != required
        or response.get("schema") != "contextoctopus.instance-activation/1"
        or response.get("instance_id") != binding["instance_id"]
        or response.get("plan_id") not in {"free", "personal_pro", "enterprise"}
        or not isinstance(response.get("catalog_version"), int)
        or response["catalog_version"] < 1
        or not isinstance(response.get("verification_keys"), list)
        or not 1 <= len(response["verification_keys"]) <= 4
        or not isinstance(response.get("refreshed_at"), str)
    ):
        raise PairingError("official activation response is invalid")
    keys: dict[str, Any] = {}
    for item in response["verification_keys"]:
        if not (
            isinstance(item, dict)
            and set(item) == {"key_id", "public_key_pem"}
            and isinstance(item.get("key_id"), str)
            and re.fullmatch(r"[a-f0-9]{16,64}", item["key_id"])
            and isinstance(item.get("public_key_pem"), str)
            and len(item["public_key_pem"]) <= 2048
        ):
            raise PairingError("activation verification key is invalid")
        try:
            public_key = serialization.load_pem_public_key(item["public_key_pem"].encode())
            der = public_key.public_bytes(
                serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo,
            )
        except (ValueError, TypeError) as error:
            raise PairingError("activation verification key is invalid") from error
        if not isinstance(public_key, Ed25519PublicKey) \
                or item["key_id"] != hashlib.sha256(der).hexdigest()[:24]:
            raise PairingError("activation verification key ID is invalid")
        keys[item["key_id"]] = public_key
    try:
        refreshed_at = datetime.datetime.fromisoformat(
            response["refreshed_at"].replace("Z", "+00:00")
        )
    except ValueError as error:
        raise PairingError("activation refresh time is invalid") from error
    if refreshed_at.tzinfo is None or abs((now - refreshed_at).total_seconds()) > 300:
        raise PairingError("activation refresh time is invalid")
    token = response["activation_token"]
    if response["plan_id"] == "free":
        if token is not None:
            raise PairingError("Free activation must not contain a lease")
        return {"state": "free", "expires_at": None, "offline_grace_until": None}
    if not isinstance(token, str) or len(token) > 16_384:
        raise PairingError("paid activation lease is missing")
    parts = token.split(".")
    if len(parts) != 3 or parts[0] != "act1" or not parts[1] or not parts[2]:
        raise PairingError("activation token format is invalid")
    try:
        payload_raw = _decode_base64url(parts[1])
        payload = json.loads(payload_raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise PairingError("activation token payload is invalid") from error
    payload_fields = {
        "schema", "audience", "issuer", "lease_id", "key_id", "account_id",
        "instance_id", "public_key_thumbprint", "plan_id", "catalog_version",
        "capabilities", "issued_at", "not_before", "expires_at", "offline_grace_until",
    }
    if (
        not isinstance(payload, dict) or set(payload) != payload_fields
        or payload.get("schema") != "contextoctopus.activation/1"
        or payload.get("audience") != "contextoctopus.instance.activation"
        or payload.get("issuer") != binding["official_home"]
        or payload.get("instance_id") != binding["instance_id"]
        or payload.get("public_key_thumbprint") != binding["public_key_thumbprint"]
        or payload.get("plan_id") != response["plan_id"]
        or payload.get("catalog_version") != response["catalog_version"]
        or not isinstance(payload.get("account_id"), str) or not payload["account_id"]
        or not isinstance(payload.get("capabilities"), list)
        or not all(isinstance(item, str) and len(item) <= 128 for item in payload["capabilities"])
        or len(set(payload["capabilities"])) != len(payload["capabilities"])
    ):
        raise PairingError("activation lease binding is invalid")
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    if _base64url(canonical) != parts[1]:
        raise PairingError("activation token payload is not canonical")
    public_key = keys.get(payload.get("key_id"))
    if public_key is None:
        raise PairingError("activation verification key is unavailable")
    try:
        public_key.verify(_decode_base64url(parts[2]), parts[1].encode("ascii"))
    except Exception as error:
        raise PairingError("activation signature is invalid") from error
    try:
        not_before = datetime.datetime.fromisoformat(payload["not_before"].replace("Z", "+00:00"))
        expires_at = datetime.datetime.fromisoformat(payload["expires_at"].replace("Z", "+00:00"))
        grace = datetime.datetime.fromisoformat(payload["offline_grace_until"].replace("Z", "+00:00"))
    except (KeyError, ValueError, AttributeError) as error:
        raise PairingError("activation lease time window is invalid") from error
    if not (not_before <= now < expires_at < grace):
        raise PairingError("fresh activation lease time window is invalid")
    return {
        "state": "active",
        "expires_at": payload["expires_at"],
        "offline_grace_until": payload["offline_grace_until"],
    }


def pair_instance(
    instance_root: Path,
    official_home: str,
    status: dict[str, Any],
    *,
    instance_name: str,
    cockpit_url: str = "/cockpit",
    post: Post = _post_json,
    now: Callable[[], datetime.datetime] = lambda: datetime.datetime.now(datetime.UTC),
) -> dict[str, Any]:
    """Register a ready Instance and persist the one-time secret owner-only."""
    instance = inspect_instance(instance_root)
    if not (
        status.get("schema") == STATUS_SCHEMA
        and status.get("ready") is True
        and status.get("instance_id") == instance["instance_id"]
        and status.get("release_id") == instance["current_release_id"]
    ):
        raise PairingError("Instance must be ready before pairing")
    name = str(instance_name or "").strip()
    if not name or len(name) > 80:
        raise PairingError("Instance name is invalid")
    origin = _official_origin(official_home)
    claim_path = instance_root / "config" / CLAIM_FILE
    binding_path = instance_root / "config" / BINDING_FILE
    if binding_path.exists() or binding_path.is_symlink():
        raise PairingError("Instance is already paired")
    if claim_path.exists() or claim_path.is_symlink():
        pending = _load_claim(instance_root)
        if _claim_expiration(pending) > now().astimezone(datetime.UTC):
            raise PairingError("an Instance claim is already pending")
        # The claim secret has no authority after the bounded Home expiry. Drop
        # it durably so retrying the ordinary pairing command creates a fresh
        # claim instead of trapping a first-time user behind manual file edits.
        _remove_expired_claim(claim_path)
    identity = ensure_instance_identity(instance_root)
    challenge = post(urljoin(origin, "/api/instances/registration-challenges"), {
        "instance_id": identity["instance_id"],
        "public_key_pem": identity["public_key_pem"],
    })
    required_challenge = {
        "challenge_id", "nonce", "instance_id", "public_key_thumbprint", "expires_at",
    }
    if set(challenge) != required_challenge \
            or not all(isinstance(challenge.get(name), str) for name in required_challenge) \
            or not _OPAQUE_ID.fullmatch(challenge["challenge_id"]) \
            or challenge.get("instance_id") != identity["instance_id"] \
            or challenge.get("public_key_thumbprint") != identity["public_key_thumbprint"] \
            or len(challenge["nonce"]) < 16 or len(challenge["nonce"]) > 128:
        raise PairingError("official Home challenge does not match this Instance")
    metadata = {
        "instance_name": name,
        "placement": _home_placement(str(instance["target"])),
        "version": status.get("version"),
        "cockpit_path": str(cockpit_url),
    }
    key = _key(instance_root)
    proof = _base64url(key.sign(_registration_message(challenge, metadata)))
    registered = post(urljoin(origin, "/api/instances/claims"), {
        "challenge_id": challenge["challenge_id"],
        "nonce": challenge["nonce"],
        "instance_id": identity["instance_id"],
        **metadata,
        "proof": proof,
    })
    required_claim = {"claim_id", "claim_secret", "human_code", "claim_path", "expires_at"}
    if set(registered) != required_claim \
            or not all(isinstance(registered.get(name), str) for name in required_claim) \
            or not _OPAQUE_ID.fullmatch(registered["claim_id"]) \
            or not registered["claim_secret"].startswith("claim1.") \
            or len(registered["claim_secret"]) > 128 \
            or not _HUMAN_CODE.fullmatch(registered["human_code"]) \
            or registered["claim_path"] not in {
                "/account#claim=" + registered["human_code"],
                "/console#claim=" + registered["human_code"],
            }:
        raise PairingError("official Home claim response is invalid")
    local_claim = {
        "schema": PAIRING_SCHEMA,
        "official_home": origin,
        "instance_id": identity["instance_id"],
        "public_key_thumbprint": identity["public_key_thumbprint"],
        **registered,
    }
    _write_private_json(claim_path, local_claim)
    return {
        "schema": PAIRING_SCHEMA,
        "state": "waiting_for_owner",
        "instance_id": identity["instance_id"],
        "public_key_thumbprint": identity["public_key_thumbprint"],
        "human_code": registered["human_code"],
        "claim_url": origin + registered["claim_path"],
        "expires_at": registered["expires_at"],
        "next_step": "open-claim-url-in-browser",
    }


def _load_claim(instance_root: Path) -> dict[str, Any]:
    path = instance_root / "config" / CLAIM_FILE
    _private_file(path)
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise PairingError("local Instance claim is unreadable") from error
    required = {
        "schema", "official_home", "instance_id", "public_key_thumbprint", "claim_id",
        "claim_secret", "human_code", "claim_path", "expires_at",
    }
    if not isinstance(document, dict) or set(document) != required or document.get("schema") != PAIRING_SCHEMA:
        raise PairingError("local Instance claim is invalid")
    return document


def _load_binding(instance_root: Path) -> dict[str, Any] | None:
    path = instance_root / "config" / BINDING_FILE
    if not path.exists() and not path.is_symlink():
        return None
    _private_file(path)
    try:
        binding = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise PairingError("local official binding is unreadable") from error
    required = {
        "schema", "official_home", "instance_id", "public_key_thumbprint",
        "plan_id", "account", "claimed_at",
    }
    if not (
        isinstance(binding, dict)
        and set(binding) == required
        and binding.get("schema") == BINDING_SCHEMA
        and binding.get("plan_id") == "free"
        and isinstance(binding.get("official_home"), str)
        and _official_origin(binding["official_home"]) == binding["official_home"]
        and isinstance(binding.get("instance_id"), str)
        and _OPAQUE_ID.fullmatch(binding["instance_id"])
        and isinstance(binding.get("public_key_thumbprint"), str)
        and re.fullmatch(r"[a-f0-9]{64}", binding["public_key_thumbprint"])
        and isinstance(binding.get("claimed_at"), str)
        and isinstance(binding.get("account"), dict)
        and set(binding["account"]) == {"owner_id", "email", "display_name", "issuer", "subject"}
        and all(isinstance(value, str) for value in binding["account"].values())
    ):
        raise PairingError("local official binding is invalid")
    return binding


def _binding_result(instance_root: Path) -> dict[str, Any] | None:
    binding = _load_binding(instance_root)
    if binding is None:
        return None
    return {
        "schema": PAIRING_SCHEMA,
        "state": "claimed",
        "instance_id": binding["instance_id"],
        "plan_id": "free",
        "owner": {
            "id": binding["account"]["owner_id"],
            "email": binding["account"]["email"],
            "display_name": binding["account"]["display_name"],
        },
        "next_step": "provision-private-owner-identity",
    }


def official_binding(instance_root: Path) -> dict[str, Any] | None:
    """Verified public binding for instance-signed official API requests."""
    binding = _load_binding(instance_root)
    if binding is None:
        return None
    instance = inspect_instance(instance_root)
    key = _key(instance_root)
    public = key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    if (binding["instance_id"] != instance["instance_id"]
            or binding["public_key_thumbprint"] != hashlib.sha256(public).hexdigest()):
        raise PairingError("official binding does not match this Instance identity")
    return binding


def sign_instance_message(instance_root: Path, message: bytes) -> bytes:
    """Sign an exact outbound message without exposing or creating a key."""
    if official_binding(instance_root) is None:
        raise PairingError("Instance has not been claimed")
    return _key(instance_root).sign(message)


def pairing_review(instance_root: Path) -> dict[str, Any]:
    """Return a restart-safe, secret-free view of the current claim step."""
    instance = inspect_instance(instance_root)
    existing_binding = _binding_result(instance_root)
    if existing_binding is not None:
        if existing_binding["instance_id"] != instance["instance_id"]:
            raise PairingError("local binding belongs to another Instance")
        return existing_binding
    claim = _load_claim(instance_root)
    if claim["instance_id"] != instance["instance_id"]:
        raise PairingError("local claim belongs to another Instance")
    return {
        "schema": PAIRING_SCHEMA,
        "state": "waiting_for_owner",
        "instance_id": claim["instance_id"],
        "human_code": claim["human_code"],
        "claim_url": claim["official_home"] + claim["claim_path"],
        "expires_at": claim["expires_at"],
        # The start of this Instance's public key fingerprint. The claim page
        # shows the same characters, so a person can tell the page is about
        # the OC in front of them. It is public and grants nothing.
        "security_code": str(claim["public_key_thumbprint"])[:16],
        "next_step": "open-claim-url-in-browser",
    }


def claim_status(
    instance_root: Path,
    *,
    post: Post = _post_json,
    now: Callable[[], datetime.datetime] = lambda: datetime.datetime.now(datetime.UTC),
) -> dict[str, Any]:
    """Poll with a fresh signed nonce and replace the secret with a binding on success."""
    instance = inspect_instance(instance_root)
    existing_binding = _binding_result(instance_root)
    if existing_binding is not None:
        if existing_binding["instance_id"] != instance["instance_id"]:
            raise PairingError("local binding belongs to another Instance")
        return existing_binding
    claim = _load_claim(instance_root)
    if claim["instance_id"] != instance["instance_id"]:
        raise PairingError("local claim belongs to another Instance")
    instant = now().astimezone(datetime.UTC)
    if _claim_expiration(claim) <= instant:
        raise PairingError("Instance claim has expired; start pairing again")
    requested_at = instant.isoformat().replace("+00:00", "Z")
    nonce = _base64url(secrets.token_bytes(18))
    secret_digest = hashlib.sha256(claim["claim_secret"].encode()).hexdigest()
    proof = _base64url(_key(instance_root).sign(_exchange_message(
        claim["claim_id"], secret_digest, nonce, requested_at,
    )))
    result = post(urljoin(
        claim["official_home"], f"/api/instances/claims/{claim['claim_id']}/exchange",
    ), {
        "claim_secret": claim["claim_secret"],
        "request_nonce": nonce,
        "requested_at": requested_at,
        "proof": proof,
    })
    if result == {"state": "pending", "retry_after_seconds": 2}:
        return {
            "schema": PAIRING_SCHEMA,
            "state": "waiting_for_owner",
            "instance_id": claim["instance_id"],
            "retry_after_seconds": 2,
        }
    if not (
        set(result) == {"state", "instance_id", "plan_id", "account"}
        and result.get("state") == "claimed"
        and result.get("instance_id") == claim["instance_id"]
        and result.get("plan_id") == "free"
        and isinstance(result.get("account"), dict)
        and set(result["account"]) == {"owner_id", "email", "display_name", "issuer", "subject"}
        and all(isinstance(value, str) for value in result["account"].values())
    ):
        raise PairingError("official Home exchange response is invalid")
    binding = {
        "schema": BINDING_SCHEMA,
        "official_home": claim["official_home"],
        "instance_id": claim["instance_id"],
        "public_key_thumbprint": claim["public_key_thumbprint"],
        "plan_id": result["plan_id"],
        "account": result["account"],
        "claimed_at": requested_at,
    }
    binding_path = instance_root / "config" / BINDING_FILE
    _write_private_json(binding_path, binding)
    claim_path = instance_root / "config" / CLAIM_FILE
    _remove_expired_claim(claim_path)
    persisted = _binding_result(instance_root)
    if persisted is None:
        raise PairingError("official binding was not persisted")
    return persisted


def refresh_activation(
    instance_root: Path,
    *,
    post: Post = _post_json,
    now: Callable[[], datetime.datetime] = lambda: datetime.datetime.now(datetime.UTC),
) -> dict[str, Any]:
    """Fetch, verify, and atomically cache the Plan lease for this paired Instance."""
    instance = inspect_instance(instance_root)
    binding = _load_binding(instance_root)
    if binding is None or binding["instance_id"] != instance["instance_id"]:
        raise PairingError("Instance must be claimed before activation refresh")
    instant = now().astimezone(datetime.UTC)
    requested_at = instant.isoformat().replace("+00:00", "Z")
    nonce = _base64url(secrets.token_bytes(18))
    proof = _base64url(_key(instance_root).sign(_activation_request_message(
        binding["instance_id"], binding["public_key_thumbprint"], nonce, requested_at,
    )))
    response = post(urljoin(
        binding["official_home"], f"/api/instances/{binding['instance_id']}/activation",
    ), {
        "request_nonce": nonce,
        "requested_at": requested_at,
        "proof": proof,
    })
    verified = _verify_activation_response(response, binding=binding, now=instant)
    cache = {
        "schema": ACTIVATION_CACHE_SCHEMA,
        "official_home": binding["official_home"],
        "instance_id": binding["instance_id"],
        "public_key_thumbprint": binding["public_key_thumbprint"],
        "plan_id": response["plan_id"],
        "catalog_version": response["catalog_version"],
        "activation_token": response["activation_token"],
        "verification_keys": response["verification_keys"],
        "refreshed_at": response["refreshed_at"],
    }
    cache_path = instance_root / "config" / ACTIVATION_CACHE_FILE
    replace = cache_path.exists() or cache_path.is_symlink()
    if replace:
        _private_file(cache_path)
    _write_private_json(
        cache_path,
        cache,
        replace=replace,
    )
    return {
        "schema": ACTIVATION_CACHE_SCHEMA,
        "state": verified["state"],
        "instance_id": binding["instance_id"],
        "plan_id": response["plan_id"],
        "catalog_version": response["catalog_version"],
        "expires_at": verified["expires_at"],
        "offline_grace_until": verified["offline_grace_until"],
        "cache_path": str(cache_path),
    }
