"""Prepare private, installer-owned state for one Personal Instance."""

from __future__ import annotations

import base64
import ipaddress
import json
import os
import secrets
import stat
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

PERSONAL_SECRETS_SCHEMA = "contextoctopus.personal-secrets/1"
PERSONAL_SECRET_FILE = "personal-secrets.json"
OPENVIKING_CONFIG_FILE = "openviking.json"

_GENERATED_NAMES = (
    "OC_ACCOUNT_SESSION_SECRET",
    "OC_IDENTITY_ASSERTION_SECRET",
    "OC_KANBOARD_API_TOKEN",
    "OC_OPENVIKING_ACCOUNT_SEED",
    "OC_OPENVIKING_ROOT_API_KEY",
)
_INPUT_NAMES = (
    "OC_EMBEDDING_API_BASE",
    "OC_EMBEDDING_API_KEY",
    "OC_EMBEDDING_DIMENSION",
    "OC_EMBEDDING_MODEL",
)
_DIRECTORIES = (
    "data/oc",
    "data/oc/providers",
    "data/oc/providers/openviking",
    "data/oc/providers/openviking/coordination",
    "data/openviking",
    "data/kanboard",
    "data/kanboard/files",
)
_MAX_FILE_BYTES = 64 * 1024


class PersonalPreparationError(RuntimeError):
    """Personal state is incomplete, unsafe, or conflicts with owned state."""


def _private_directory(path: Path) -> None:
    try:
        info = path.lstat()
    except OSError as error:
        raise PersonalPreparationError("Personal directory is unavailable") from error
    if not (
        stat.S_ISDIR(info.st_mode)
        and info.st_uid == os.geteuid()
        and stat.S_IMODE(info.st_mode) == 0o700
    ):
        raise PersonalPreparationError("Personal directory ownership or mode is invalid")


def _ensure_directory(path: Path) -> None:
    if path.exists() or path.is_symlink():
        _private_directory(path)
        return
    try:
        path.mkdir(mode=0o700)
    except OSError as error:
        raise PersonalPreparationError("Personal directory cannot be created") from error
    _private_directory(path)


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


def _model_endpoint(value: Any) -> str:
    endpoint = _safe_text(value, "embedding API endpoint", maximum=2048)
    try:
        parsed = urlsplit(endpoint)
        port = parsed.port
    except ValueError as error:
        raise PersonalPreparationError("embedding API endpoint is invalid") from error
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or port == 0
    ):
        raise PersonalPreparationError("embedding API endpoint is invalid")
    if parsed.scheme == "http":
        local_names = {"localhost", "host.docker.internal"}
        try:
            address = ipaddress.ip_address(parsed.hostname)
        except ValueError:
            private = parsed.hostname in local_names
        else:
            private = address.is_loopback or address.is_private
        if not private:
            raise PersonalPreparationError("public embedding API endpoints must use HTTPS")
    return endpoint


def validate_model_endpoint(value: Any) -> str:
    """Validate one local onboarding model endpoint without retaining credentials."""
    return _model_endpoint(value)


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
    if environment.get("OC_COOKIE_SECURE") not in {"0", "1"}:
        raise PersonalPreparationError("private cookie policy must be explicit")
    hosts = _safe_text(environment.get("OC_APP_ALLOWED_HOSTS"), "allowed hosts", maximum=2048)
    if any(not item.strip() or "://" in item for item in hosts.split(",")):
        raise PersonalPreparationError("allowed hosts are invalid")
    validate_handoff_public_key(environment)


def _dimension(value: Any) -> int:
    if not isinstance(value, str) or not value.isascii() or not value.isdecimal():
        raise PersonalPreparationError("embedding dimension must be a decimal integer")
    result = int(value)
    if not 1 <= result <= 65536:
        raise PersonalPreparationError("embedding dimension is outside the supported range")
    return result


def _load_generated(path: Path) -> dict[str, str]:
    document = _read_private_json(path)
    if set(document) != {"schema", "environment"} or document.get("schema") != PERSONAL_SECRETS_SCHEMA:
        raise PersonalPreparationError("Personal generated secret schema is invalid")
    environment = document.get("environment")
    if not isinstance(environment, dict) or set(environment) != set(_GENERATED_NAMES):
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
        for name in (
            "OC_ACCOUNT_SESSION_SECRET",
            "OC_IDENTITY_ASSERTION_SECRET",
            "OC_KANBOARD_API_TOKEN",
        )
    }
    from deployment.openviking_bootstrap import (
        OPENVIKING_CLIENT_FILE,
        load_openviking_client,
    )

    client_path = instance_root / "config" / OPENVIKING_CLIENT_FILE
    if allow_unprovisioned and not client_path.exists() and not client_path.is_symlink():
        environment["OC_OPENVIKING_API_KEY"] = "bootstrap-pending"
        return environment
    try:
        environment["OC_OPENVIKING_API_KEY"] = load_openviking_client(instance_root)
    except (OSError, RuntimeError, ValueError):
        raise PersonalPreparationError("OpenViking Instance account is not provisioned") from None
    return environment


def _ensure_generated(instance_root: Path) -> tuple[dict[str, str], bool]:
    path = instance_root / "config" / PERSONAL_SECRET_FILE
    if path.exists() or path.is_symlink():
        return _load_generated(path), False
    environment = {name: secrets.token_urlsafe(48) for name in _GENERATED_NAMES}
    _write_private_json(path, {
        "schema": PERSONAL_SECRETS_SCHEMA,
        "environment": environment,
    })
    return environment, True


def _openviking_document(environment: dict[str, str], generated: dict[str, str]) -> dict[str, Any]:
    missing = [name for name in _INPUT_NAMES if name not in environment]
    if missing:
        raise PersonalPreparationError("embedding provider setup is incomplete")
    dimension = _dimension(environment["OC_EMBEDDING_DIMENSION"])
    return {
        "server": {
            "host": "0.0.0.0",
            "port": 1933,
            "auth_mode": "api_key",
            "root_api_key": generated["OC_OPENVIKING_ROOT_API_KEY"],
        },
        "storage": {
            "workspace": "/var/lib/openviking/workspace",
            "agfs": {"backend": "local"},
            "vectordb": {"backend": "local", "dimension": dimension},
        },
        "embedding": {
            "dense": {
                "provider": "openai",
                "model": _safe_text(environment["OC_EMBEDDING_MODEL"], "embedding model", maximum=256),
                "api_base": _model_endpoint(environment["OC_EMBEDDING_API_BASE"]),
                "api_key": _safe_text(environment["OC_EMBEDDING_API_KEY"], "embedding API key"),
                "dimension": dimension,
                "encoding_format": "float",
            },
        },
    }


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
        _ensure_directory(instance_root / relative)
    generated, secrets_created = _ensure_generated(instance_root)
    config = _openviking_document(environment, generated)
    config_path = instance_root / "config" / OPENVIKING_CONFIG_FILE
    if config_path.exists() or config_path.is_symlink():
        if _read_private_json(config_path) != config:
            raise PersonalPreparationError("OpenViking configuration conflicts with existing Instance state")
        config_created = False
    else:
        _write_private_json(config_path, config)
        config_created = True
    return {
        "schema": "contextoctopus.personal-preparation/1",
        "prepared": True,
        "secrets_created": secrets_created,
        "openviking_config_created": config_created,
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
