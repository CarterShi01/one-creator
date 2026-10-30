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
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from deployment.instance import inspect_instance
from deployment.status import STATUS_SCHEMA

PAIRING_SCHEMA = "contextoctopus.instance-pairing/1"
BINDING_SCHEMA = "contextoctopus.official-binding/1"
KEY_FILE = "official-instance-key.pem"
CLAIM_FILE = "official-claim.json"
BINDING_FILE = "official-binding.json"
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
    if not (
        stat.S_ISREG(info.st_mode)
        and info.st_uid == os.geteuid()
        and info.st_nlink == 1
        and stat.S_IMODE(info.st_mode) == 0o600
    ):
        raise PairingError("private pairing state ownership or mode is invalid")


def _write_private(path: Path, payload: bytes, *, replace: bool = False) -> None:
    if not path.parent.is_dir() or path.parent.is_symlink():
        raise PairingError("Instance config directory is unavailable")
    parent = path.parent.lstat()
    if parent.st_uid != os.geteuid() or stat.S_IMODE(parent.st_mode) != 0o700:
        raise PairingError("Instance config directory must be owner-only")
    temporary = path.parent / f".{path.name}.{secrets.token_hex(8)}"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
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
        os.chmod(path, 0o600, follow_symlinks=False)
        parent_descriptor = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent_descriptor)
        finally:
            os.close(parent_descriptor)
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


def _registration_message(challenge: dict[str, Any]) -> bytes:
    return "\n".join((
        "contextoctopus.instance-registration/1",
        challenge["challenge_id"],
        challenge["nonce"],
        challenge["instance_id"],
        challenge["public_key_thumbprint"],
        challenge["expires_at"],
    )).encode()


def _exchange_message(claim_id: str, secret_digest: str, nonce: str, requested_at: str) -> bytes:
    return "\n".join((
        "contextoctopus.instance-claim-exchange/1",
        claim_id,
        secret_digest,
        nonce,
        requested_at,
    )).encode()


def pair_instance(
    instance_root: Path,
    official_home: str,
    status: dict[str, Any],
    *,
    instance_name: str,
    post: Post = _post_json,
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
        raise PairingError("an Instance claim is already pending")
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
    key = _key(instance_root)
    proof = _base64url(key.sign(_registration_message(challenge)))
    registered = post(urljoin(origin, "/api/instances/claims"), {
        "challenge_id": challenge["challenge_id"],
        "nonce": challenge["nonce"],
        "instance_id": identity["instance_id"],
        "instance_name": name,
        "placement": str(instance["target"]).replace("-", "_"),
        "version": status.get("version"),
        "cockpit_path": "/cockpit",
        "proof": proof,
    })
    required_claim = {"claim_id", "claim_secret", "human_code", "claim_path", "expires_at"}
    if set(registered) != required_claim \
            or not all(isinstance(registered.get(name), str) for name in required_claim) \
            or not _OPAQUE_ID.fullmatch(registered["claim_id"]) \
            or not registered["claim_secret"].startswith("claim1.") \
            or len(registered["claim_secret"]) > 128 \
            or not _HUMAN_CODE.fullmatch(registered["human_code"]) \
            or registered["claim_path"] != "/app#claim=" + registered["human_code"]:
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


def _binding_result(instance_root: Path) -> dict[str, Any] | None:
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
        and isinstance(binding.get("account"), dict)
        and set(binding["account"]) == {"owner_id", "email", "display_name", "issuer", "subject"}
        and all(isinstance(value, str) for value in binding["account"].values())
    ):
        raise PairingError("local official binding is invalid")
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
    requested_at = now().astimezone(datetime.UTC).isoformat().replace("+00:00", "Z")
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
    claim_path.unlink()
    directory = os.open(claim_path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
    persisted = _binding_result(instance_root)
    if persisted is None:
        raise PairingError("official binding was not persisted")
    return persisted

