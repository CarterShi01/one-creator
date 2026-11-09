"""Prepare private, installer-owned state for one Personal Instance."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import stat
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

PERSONAL_SECRETS_SCHEMA = "contextoctopus.personal-secrets/1"
PERSONAL_SECRET_FILE = "personal-secrets.json"
_LEGACY_GENERATED_NAMES = (
    "OC_ACCOUNT_SESSION_SECRET",
    "OC_IDENTITY_ASSERTION_SECRET",
    "OC_KANBOARD_API_TOKEN",
)
_PREVIOUS_GENERATED_NAMES = _LEGACY_GENERATED_NAMES + (
    "OC_OMNIGENT_MACHINE_CLIENT_SECRET",
    "OC_OMNIGENT_OIDC_CLIENT_SECRET",
    "OC_OMNIGENT_OIDC_COOKIE_SECRET",
    "OC_OMNIGENT_POSTGRES_PASSWORD",
    "OC_OIDC_SIGNING_PRIVATE_KEY_B64",
    "OC_PREFECT_POSTGRES_PASSWORD",
)
_GENERATED_NAMES = _PREVIOUS_GENERATED_NAMES + (
    "OC_AUTOMATION_TEAM_TOKEN",
)
_DIRECTORIES = (
    "data/oc",
    "data/oc/content",
    "data/kanboard",
    "data/kanboard/files",
    "data/omnigent",
    "data/omnigent/data",
    "data/omnigent/postgres",
    "data/prefect",
    "data/prefect/postgres",
    "data/prefect/server",
    "data/prefect/worker",
)
_MAX_FILE_BYTES = 64 * 1024
_POSTGRES_CONTAINER_UID = 70


class PersonalPreparationError(RuntimeError):
    """Personal state is incomplete, unsafe, or conflicts with owned state."""


def _private_directory(path: Path, *, allowed_uids: frozenset[int] | None = None) -> None:
    try:
        info = path.lstat()
    except OSError as error:
        raise PersonalPreparationError("Personal directory is unavailable") from error
    if not (
        stat.S_ISDIR(info.st_mode)
        and info.st_uid in (allowed_uids or frozenset({os.geteuid()}))
        and stat.S_IMODE(info.st_mode) == 0o700
    ):
        raise PersonalPreparationError("Personal directory ownership or mode is invalid")


def _ensure_directory(path: Path, *, allowed_uids: frozenset[int] | None = None) -> None:
    if path.exists() or path.is_symlink():
        _private_directory(path, allowed_uids=allowed_uids)
        return
    try:
        path.mkdir(mode=0o700)
    except OSError as error:
        raise PersonalPreparationError("Personal directory cannot be created") from error
    _private_directory(path, allowed_uids=allowed_uids)


def _read_private_json(path: Path) -> dict[str, Any]:
    try:
        info = path.lstat()
        if not (
            stat.S_ISREG(info.st_mode)
            and info.st_uid == os.geteuid()
            and info.st_nlink == 1
            and stat.S_IMODE(info.st_mode) == 0o600
            and info.st_size <= _MAX_FILE_BYTES
        ):
            raise PersonalPreparationError("Personal private file ownership or mode is invalid")
        value = json.loads(path.read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise PersonalPreparationError("Personal private file is unreadable") from error
    if not isinstance(value, dict):
        raise PersonalPreparationError("Personal private file must contain an object")
    return value


def _write_private_json(path: Path, document: dict[str, Any]) -> None:
    payload = (json.dumps(document, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n").encode()
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(path, flags, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(path, 0o600, follow_symlinks=False)
        parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
    except OSError as error:
        raise PersonalPreparationError("Personal private file cannot be created") from error


def _safe_text(value: Any, label: str, *, maximum: int = 4096) -> str:
    if not isinstance(value, str) or not value or len(value) > maximum:
        raise PersonalPreparationError(f"{label} is required")
    if "$" in value or "REPLACE_" in value or any(ord(character) < 32 or ord(character) == 127 for character in value):
        raise PersonalPreparationError(f"{label} contains an unsafe value")
    return value


def _origin(value: Any, label: str, *, allow_local_http: bool) -> str:
    origin = _safe_text(value, label, maximum=2048)
    try:
        parsed = urlsplit(origin)
        port = parsed.port
    except ValueError as error:
        raise PersonalPreparationError(f"{label} is invalid") from error
    local = parsed.hostname in {"127.0.0.1", "::1", "localhost"}
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or parsed.path not in {"", "/"}
        or port == 0
        or (parsed.scheme != "https" and not (allow_local_http and local))
    ):
        raise PersonalPreparationError(f"{label} is invalid")
    return origin.rstrip("/")


def _validate_public_input(environment: dict[str, str]) -> None:
    _origin(environment.get("OC_OFFICIAL_HOME_ORIGIN"), "official Home origin", allow_local_http=False)
    _origin(environment.get("OC_PRIVATE_PUBLIC_ORIGIN"), "private Cockpit origin", allow_local_http=True)
    _origin(environment.get("OC_OMNIGENT_PUBLIC_ORIGIN"), "private Workbench origin", allow_local_http=True)
    if environment.get("OC_COOKIE_SECURE") not in {"0", "1"}:
        raise PersonalPreparationError("private cookie policy must be explicit")
    hosts = _safe_text(environment.get("OC_APP_ALLOWED_HOSTS"), "allowed hosts", maximum=2048)
    if any(not item.strip() or "://" in item for item in hosts.split(",")):
        raise PersonalPreparationError("allowed hosts are invalid")
    validate_handoff_public_key(environment)


def _load_generated(path: Path) -> dict[str, str]:
    document = _read_private_json(path)
    if set(document) != {"schema", "environment"} or document.get("schema") != PERSONAL_SECRETS_SCHEMA:
        raise PersonalPreparationError("Personal generated secret schema is invalid")
    environment = document.get("environment")
    if not isinstance(environment, dict) or frozenset(environment) not in {
        frozenset(_GENERATED_NAMES),
        frozenset(_PREVIOUS_GENERATED_NAMES),
        frozenset(_LEGACY_GENERATED_NAMES),
    }:
        raise PersonalPreparationError("Personal generated secret set is invalid")
    for value in environment.values():
        if not isinstance(value, str) or len(value) < 48 or not value.isascii():
            raise PersonalPreparationError("Personal generated secret value is invalid")
    return dict(environment)


def load_personal_secrets(instance_root: Path) -> dict[str, str]:
    """Load already-generated Instance secrets for update and rollback."""
    return _load_generated(instance_root / "config" / PERSONAL_SECRET_FILE)


def load_personal_runtime_environment(
    instance_root: Path,
    *,
    allow_unprovisioned: bool = False,
) -> dict[str, str]:
    """Return only credentials required by long-running Personal services."""
    generated = load_personal_secrets(instance_root)
    environment = {
        name: generated[name]
        for name in _GENERATED_NAMES
        if name in generated
    }
    if {
        "OC_OMNIGENT_MACHINE_CLIENT_SECRET",
        "OC_OMNIGENT_OIDC_COOKIE_SECRET",
    }.issubset(generated):
        environment["OC_OMNIGENT_MACHINE_CLIENT_SECRET_HASH"] = hmac.new(
            bytes.fromhex(generated["OC_OMNIGENT_OIDC_COOKIE_SECRET"]),
            generated["OC_OMNIGENT_MACHINE_CLIENT_SECRET"].encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
    return environment


def _new_generated_value(name: str) -> str:
    if name == "OC_OMNIGENT_OIDC_COOKIE_SECRET":
        return secrets.token_hex(32)
    if name == "OC_OIDC_SIGNING_PRIVATE_KEY_B64":
        key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        body = key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        return base64.b64encode(body).decode("ascii")
    return secrets.token_urlsafe(48)


def _replace_generated(path: Path, environment: dict[str, str]) -> None:
    temporary = path.parent / f".{path.name}.{secrets.token_hex(8)}"
    _write_private_json(temporary, {
        "schema": PERSONAL_SECRETS_SCHEMA,
        "environment": environment,
    })
    try:
        os.replace(temporary, path)
        os.chmod(path, 0o600, follow_symlinks=False)
        parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
    except OSError as error:
        raise PersonalPreparationError("Personal generated secrets cannot be upgraded") from error
    finally:
        if temporary.exists():
            temporary.unlink()


def upgrade_personal_secrets(
    instance_root: Path,
    *,
    apply: bool = False,
) -> dict[str, str]:
    """Add installer-owned credentials introduced after an Instance install."""
    if apply is not True:
        raise PersonalPreparationError("Personal secret upgrade requires apply")
    path = instance_root / "config" / PERSONAL_SECRET_FILE
    if not (path.exists() or path.is_symlink()):
        raise PersonalPreparationError("Personal generated secrets are unavailable")
    environment = _load_generated(path)
    changed = False
    for name in _GENERATED_NAMES:
        if name not in environment:
            environment[name] = _new_generated_value(name)
            changed = True
    if changed:
        _replace_generated(path, environment)
    return environment


def _ensure_generated(instance_root: Path) -> tuple[dict[str, str], bool]:
    path = instance_root / "config" / PERSONAL_SECRET_FILE
    if path.exists() or path.is_symlink():
        return upgrade_personal_secrets(instance_root, apply=True), False
    environment = {name: _new_generated_value(name) for name in _GENERATED_NAMES}
    _write_private_json(path, {
        "schema": PERSONAL_SECRETS_SCHEMA,
        "environment": environment,
    })
    return environment, True


def prepare_personal_runtime(
    instance_root: Path,
    environment: dict[str, str],
    *,
    apply: bool = False,
) -> dict[str, Any]:
    """Create closed Personal bind sources and stable local-only credentials."""
    if apply is not True:
        raise PersonalPreparationError("Personal preparation requires apply")
    if os.geteuid() == 0 or os.getegid() == 0:
        raise PersonalPreparationError("Personal runtime must be installed by a non-root user")
    _private_directory(instance_root)
    _validate_public_input(environment)
    for relative in _DIRECTORIES:
        allowed_uids = None
        if relative in {"data/omnigent/postgres", "data/prefect/postgres"}:
            # The pinned Alpine PostgreSQL entrypoint starts as root exactly to
            # hand its bind root to uid 70, then drops privilege. A resumed
            # install/update accepts that known transition while every other
            # instance directory remains owned by the installing user.
            allowed_uids = frozenset({os.geteuid(), _POSTGRES_CONTAINER_UID})
        _ensure_directory(instance_root / relative, allowed_uids=allowed_uids)
    _generated, secrets_created = _ensure_generated(instance_root)
    from storage.providers.local import LocalContentConfig, LocalContentStore

    try:
        LocalContentStore(LocalContentConfig(instance_root / "data/oc/content")).initialize()
    except (OSError, RuntimeError, ValueError) as error:
        raise PersonalPreparationError("local content storage cannot be initialized") from error
    return {
        "schema": "contextoctopus.personal-preparation/1",
        "prepared": True,
        "secrets_created": secrets_created,
        "content_provider": "local",
        "local_content_initialized": True,
        "directory_count": len(_DIRECTORIES),
    }


def validate_handoff_public_key(environment: dict[str, str]) -> None:
    """Reject malformed official Home verification material before Compose."""
    raw = environment.get("OC_HOME_HANDOFF_VERIFY_PUBLIC_KEY_B64")
    try:
        decoded = base64.b64decode(str(raw or ""), validate=True)
        key = serialization.load_pem_public_key(decoded)
    except (ValueError, TypeError) as error:
        raise PersonalPreparationError("official Home handoff public key is invalid") from error
    if len(decoded) > 2048 or not isinstance(key, Ed25519PublicKey):
        raise PersonalPreparationError("official Home handoff public key is invalid")
