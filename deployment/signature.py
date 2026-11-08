"""Sign and verify releases with the ContextOctopus-owned release key."""

from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import json
import os
import stat
from pathlib import Path
from typing import Any, Final

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from deployment.release import Release, ReleaseError, load_release

SIGNATURE_SCHEMA: Final = "contextoctopus.release-signature/2"
SIGNATURE_FILE: Final = "release.signature.json"
SIGNATURE_ALGORITHM: Final = "ed25519"
SIGNATURE_AUTHORITY: Final = "contextoctopus-official-release-v1"

# This public key is product trust material, not a CI identity. Its private half
# is held outside the repository on the controlled release machine.
PINNED_RELEASE_PUBLIC_KEY_B64: Final = (
    "rpO/4qFr05C2WiIrf0uznnhW2jDxe2r2rEqXHGzrZVo="
)
PINNED_RELEASE_PUBLIC_KEY: Final = base64.b64decode(PINNED_RELEASE_PUBLIC_KEY_B64)
RELEASE_KEY_ID: Final = "sha256:" + hashlib.sha256(PINNED_RELEASE_PUBLIC_KEY).hexdigest()

_MAX_SIGNATURE_BYTES = 4096
_MAX_PRIVATE_KEY_BYTES = 16 * 1024
_SIGNATURE_FIELDS = {
    "algorithm",
    "key_id",
    "manifest_sha256",
    "schema",
    "signature",
}


class ReleaseSigningError(RuntimeError):
    """Release signing material or output violates the closed trust contract."""


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ReleaseSigningError("release signature contains a duplicate key")
        result[key] = value
    return result


def _message(manifest_sha256: str) -> bytes:
    return (
        "ContextOctopus Personal release signature v2\n"
        f"{manifest_sha256}\n"
    ).encode("ascii")


def _signature_digest(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _failure(reason: str) -> dict[str, Any]:
    return {
        "schema": SIGNATURE_SCHEMA,
        "verified": False,
        "reason": reason,
    }


def verify_release_signature(
    release: Release,
    *,
    public_key: bytes = PINNED_RELEASE_PUBLIC_KEY,
) -> dict[str, Any]:
    """Verify a release without a network service or third-party trust root."""
    signature_path = release.root / SIGNATURE_FILE
    try:
        info = signature_path.lstat()
    except OSError:
        return _failure("signature-missing")
    if not (
        stat.S_ISREG(info.st_mode)
        and info.st_nlink == 1
        and 0 < info.st_size <= _MAX_SIGNATURE_BYTES
    ):
        return _failure("signature-unsafe")
    try:
        raw = signature_path.read_bytes()
        document = json.loads(raw, object_pairs_hook=_pairs)
    except ReleaseSigningError:
        return _failure("signature-invalid")
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return _failure("signature-unreadable")
    if not isinstance(document, dict) or set(document) != _SIGNATURE_FIELDS:
        return _failure("signature-invalid")
    key_id = "sha256:" + hashlib.sha256(public_key).hexdigest()
    if (
        document.get("schema") != SIGNATURE_SCHEMA
        or document.get("algorithm") != SIGNATURE_ALGORITHM
        or document.get("key_id") != key_id
        or document.get("manifest_sha256") != release.manifest_sha256
    ):
        return _failure("signature-trust-mismatch")
    encoded = document.get("signature")
    if not isinstance(encoded, str) or len(encoded) > 128:
        return _failure("signature-invalid")
    try:
        signature = base64.b64decode(encoded, validate=True)
        if len(signature) != 64 or base64.b64encode(signature).decode("ascii") != encoded:
            return _failure("signature-invalid")
        Ed25519PublicKey.from_public_bytes(public_key).verify(
            signature,
            _message(release.manifest_sha256),
        )
        signature_sha256 = _signature_digest(signature_path)
    except (ValueError, InvalidSignature, binascii.Error):
        return _failure("signature-invalid")
    except OSError:
        return _failure("signature-unreadable")
    return {
        "schema": SIGNATURE_SCHEMA,
        "verified": True,
        "reason": "verified",
        "release_id": release.release_id,
        "manifest_sha256": release.manifest_sha256,
        "authority": SIGNATURE_AUTHORITY,
        "algorithm": SIGNATURE_ALGORITHM,
        "key_id": key_id,
        "signature_sha256": signature_sha256,
    }


def signature_matches_release(signature: dict[str, Any], release: Release) -> bool:
    """Bind previously returned verification evidence to its staged bytes."""
    try:
        signature_sha256 = _signature_digest(release.root / SIGNATURE_FILE)
    except OSError:
        return False
    return bool(
        signature.get("schema") == SIGNATURE_SCHEMA
        and signature.get("verified") is True
        and signature.get("release_id") == release.release_id
        and signature.get("manifest_sha256") == release.manifest_sha256
        and signature.get("authority") == SIGNATURE_AUTHORITY
        and signature.get("algorithm") == SIGNATURE_ALGORITHM
        and signature.get("key_id") == RELEASE_KEY_ID
        and signature.get("signature_sha256") == signature_sha256
    )


def sign_release(
    release: Release,
    private_key_path: Path,
    *,
    expected_public_key: bytes = PINNED_RELEASE_PUBLIC_KEY,
    apply: bool = False,
) -> dict[str, Any]:
    """Write one canonical signature with the externally held official key."""
    if apply is not True:
        raise ReleaseSigningError("release signing requires apply")
    if not private_key_path.is_absolute():
        raise ReleaseSigningError("private key path must be absolute")
    try:
        info = private_key_path.lstat()
    except OSError as error:
        raise ReleaseSigningError("private release key is unavailable") from error
    if not (
        stat.S_ISREG(info.st_mode)
        and info.st_uid == os.geteuid()
        and info.st_nlink == 1
        and stat.S_IMODE(info.st_mode) == 0o600
        and 0 < info.st_size <= _MAX_PRIVATE_KEY_BYTES
    ):
        raise ReleaseSigningError("private release key must be an owner-only regular file")
    target = release.root / SIGNATURE_FILE
    if target.exists() or target.is_symlink():
        raise ReleaseSigningError("signature destination must be absent")
    try:
        loaded = serialization.load_pem_private_key(
            private_key_path.read_bytes(),
            password=None,
        )
    except (OSError, ValueError, TypeError) as error:
        raise ReleaseSigningError("private release key is unreadable") from error
    if not isinstance(loaded, Ed25519PrivateKey):
        raise ReleaseSigningError("private release key is not Ed25519")
    public_key = loaded.public_key().public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )
    if public_key != expected_public_key:
        raise ReleaseSigningError("private release key does not match the pinned public key")
    key_id = "sha256:" + hashlib.sha256(public_key).hexdigest()
    signature = loaded.sign(_message(release.manifest_sha256))
    document = {
        "algorithm": SIGNATURE_ALGORITHM,
        "key_id": key_id,
        "manifest_sha256": release.manifest_sha256,
        "schema": SIGNATURE_SCHEMA,
        "signature": base64.b64encode(signature).decode("ascii"),
    }
    encoded = (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode()
    try:
        descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o400)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
    except OSError as error:
        try:
            target.unlink()
        except OSError:
            pass
        raise ReleaseSigningError("release signature cannot be written") from error
    result = verify_release_signature(release, public_key=expected_public_key)
    if result.get("verified") is not True:
        try:
            target.unlink()
        except OSError:
            pass
        raise ReleaseSigningError("release signature self-verification failed")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    sign = subparsers.add_parser("sign")
    sign.add_argument("--release-dir", type=Path, required=True)
    sign.add_argument("--private-key", type=Path, required=True)
    verify = subparsers.add_parser("verify")
    verify.add_argument("--release-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        release = load_release(args.release_dir.resolve())
        if args.command == "sign":
            result = sign_release(
                release,
                args.private_key.resolve(),
                apply=True,
            )
        else:
            result = verify_release_signature(release)
    except (ReleaseError, ReleaseSigningError) as error:
        print(json.dumps({"ok": False, "reason": str(error)}, sort_keys=True))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0 if result.get("verified") is True else 1


if __name__ == "__main__":
    raise SystemExit(main())
