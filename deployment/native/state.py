"""Owner-private state of one native Instance: layout, placement and secrets.

The Instance root keeps the closed layout of :mod:`deployment.instance`
(``config``, ``data``, ``releases``, ``backups``, ``state``) so the official
pairing and first-boot contracts apply unchanged.  Native-specific material:

* ``config/native.json`` — loopback placement (stable ports and origins) and
  the official Home binding.  Ports are chosen once: MCP OAuth issuers, the
  Workbench OIDC redirect and every connected Agent embed these origins.
* ``config/native-secrets.json`` — machine secrets generated on first run;
  never shown to a person, never shared with the human Account.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import socket
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from deployment import portable
from deployment.instance import (
    InstanceError, initialize_instance, inspect_instance, record_native_runtime,
)

CONFIG_FILE = "native.json"
CONFIG_SCHEMA = "contextoctopus.native-config/1"
SECRETS_FILE = "native-secrets.json"
SECRETS_SCHEMA = "contextoctopus.native-secrets/1"
DEFAULT_OC_PORT = 8787
DEFAULT_WORKBENCH_PORT = 6767
SECRET_NAMES = (
    "OC_ACCOUNT_SESSION_SECRET",
    "OC_IDENTITY_ASSERTION_SECRET",
    "OC_OMNIGENT_MACHINE_CLIENT_SECRET",
    "OC_OMNIGENT_OIDC_CLIENT_SECRET",
    "OC_OMNIGENT_OIDC_COOKIE_SECRET",
    "OC_OIDC_SIGNING_PRIVATE_KEY_B64",
)
DATA_DIRECTORIES = (
    "data/oc",
    "data/oc/content",
    "data/omnigent",
    "data/omnigent/data",
    "data/omnigent/home",
    "data/prefect",
    "data/prefect/server",
    "data/prefect/worker",
    "state/logs",
    "state/native",
)


class NativeStateError(RuntimeError):
    """Native Instance state is missing, unsafe, or inconsistent."""


def default_root() -> Path:
    """The per-user Instance directory for this operating system."""
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "OC" / "instance"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "OC" / "instance"
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "oc" / "instance"


@dataclass(frozen=True, slots=True)
class Placement:
    """Stable loopback placement of one native Instance."""

    instance_id: str
    oc_port: int
    workbench_port: int
    official_home: str
    handoff_public_key_b64: str
    created_at: str

    @property
    def origin(self) -> str:
        return f"http://127.0.0.1:{self.oc_port}"

    @property
    def workbench_origin(self) -> str:
        return f"http://127.0.0.1:{self.workbench_port}"

    def document(self) -> dict[str, Any]:
        return {
            "schema": CONFIG_SCHEMA,
            "instance_id": self.instance_id,
            "oc_port": self.oc_port,
            "workbench_port": self.workbench_port,
            "official_home": self.official_home,
            "handoff_public_key_b64": self.handoff_public_key_b64,
            "created_at": self.created_at,
        }


# --------------------------------------------------------------------------
# Private files


def _check_private_directory(path: Path) -> None:
    try:
        info = path.lstat()
    except OSError as error:
        raise NativeStateError("Instance directory is missing") from error
    if not portable.private_directory(info):
        raise NativeStateError("Instance directory must be a real owner-only directory")


def ensure_private_directory(path: Path) -> None:
    if not path.exists() and not path.is_symlink():
        path.mkdir(mode=0o700, parents=False)
    _check_private_directory(path)


def read_private_json(path: Path, *, limit: int = 256 * 1024) -> dict[str, Any]:
    try:
        info = path.lstat()
        if not portable.private_file(info) or info.st_size > limit:
            raise NativeStateError(f"{path.name} ownership, mode or size is invalid")
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise NativeStateError(f"{path.name} is unreadable") from error
    if not isinstance(document, dict):
        raise NativeStateError(f"{path.name} is invalid")
    return document


def write_private_json(path: Path, document: dict[str, Any]) -> None:
    """Atomically replace one owner-only JSON document."""
    _check_private_directory(path.parent)
    payload = (json.dumps(document, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    temporary = path.parent / f".{path.name}.{secrets.token_hex(8)}"
    descriptor = os.open(temporary, portable.no_follow(os.O_WRONLY | os.O_CREAT | os.O_EXCL), 0o600)
    try:
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)
    try:
        os.replace(temporary, path)
        portable.restrict(path, 0o600)
        portable.fsync_directory(path.parent)
    finally:
        if temporary.exists():
            temporary.unlink()


# --------------------------------------------------------------------------
# Ports


def port_available(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if os.name != "nt":
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _choose_port(preferred: int, taken: set[int]) -> int:
    if preferred not in taken and port_available(preferred):
        return preferred
    for _ in range(32):
        candidate = free_port()
        if candidate not in taken:
            return candidate
    raise NativeStateError("no free loopback port is available")


# --------------------------------------------------------------------------
# Secrets


def _new_secret(name: str) -> str:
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


def _ensure_secrets(root: Path) -> bool:
    path = root / "config" / SECRETS_FILE
    if path.exists() or path.is_symlink():
        load_secrets(root)
        return False
    write_private_json(path, {
        "schema": SECRETS_SCHEMA,
        "environment": {name: _new_secret(name) for name in SECRET_NAMES},
    })
    return True


def load_secrets(root: Path) -> dict[str, str]:
    """Return the service secrets plus values derived from them."""
    document = read_private_json(root / "config" / SECRETS_FILE)
    environment = document.get("environment")
    if (document.get("schema") != SECRETS_SCHEMA or not isinstance(environment, dict)
            or set(environment) != set(SECRET_NAMES)
            or any(not isinstance(value, str) or len(value) < 48 or not value.isascii()
                   for value in environment.values())):
        raise NativeStateError("native secrets are invalid")
    result = dict(environment)
    result["OC_OMNIGENT_MACHINE_CLIENT_SECRET_HASH"] = hmac.new(
        bytes.fromhex(environment["OC_OMNIGENT_OIDC_COOKIE_SECRET"]),
        environment["OC_OMNIGENT_MACHINE_CLIENT_SECRET"].encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return result


# --------------------------------------------------------------------------
# Placement


def _validate_public_key(value: str) -> None:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    try:
        decoded = base64.b64decode(value, validate=True)
        key = serialization.load_pem_public_key(decoded)
    except (ValueError, TypeError) as error:
        raise NativeStateError("official Home handoff public key is invalid") from error
    if len(decoded) > 2048 or not isinstance(key, Ed25519PublicKey):
        raise NativeStateError("official Home handoff public key is invalid")


def load_placement(root: Path) -> Placement:
    document = read_private_json(root / "config" / CONFIG_FILE)
    fields = {"schema", "instance_id", "oc_port", "workbench_port", "official_home",
              "handoff_public_key_b64", "created_at"}
    if set(document) != fields or document.get("schema") != CONFIG_SCHEMA:
        raise NativeStateError("native placement is invalid")
    for name in ("oc_port", "workbench_port"):
        value = document[name]
        if type(value) is not int or not 1024 <= value <= 65535:
            raise NativeStateError("native placement port is invalid")
    if document["oc_port"] == document["workbench_port"]:
        raise NativeStateError("native placement ports collide")
    if not str(document["official_home"]).startswith("https://"):
        raise NativeStateError("native official Home must be HTTPS")
    _validate_public_key(str(document["handoff_public_key_b64"]))
    return Placement(**{key: document[key] for key in fields - {"schema"}})


def is_initialized(root: Path) -> bool:
    return (root / "config" / CONFIG_FILE).exists()


def initialize(
    root: Path,
    *,
    release_id: str,
    official_home: str,
    handoff_public_key_b64: str,
    oc_port: int = DEFAULT_OC_PORT,
    workbench_port: int = DEFAULT_WORKBENCH_PORT,
    instance_id: str | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Create (or idempotently reconcile) one native Instance."""
    if not root.is_absolute():
        raise NativeStateError("Instance root must be absolute")
    _validate_public_key(handoff_public_key_b64)
    if not official_home.startswith("https://"):
        raise NativeStateError("official Home must be HTTPS")
    created_at = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    existing: Placement | None = None
    if is_initialized(root):
        existing = load_placement(root)
        instance_id = existing.instance_id
        created_at = existing.created_at
    else:
        if instance_id is not None and not re.fullmatch(r"[0-9a-f]{32}", instance_id):
            raise NativeStateError("Instance ID is invalid")
        instance_id = instance_id or secrets.token_hex(16)
        if root.exists() and any(root.iterdir()):
            try:
                instance_id = inspect_instance(root)["instance_id"]
            except InstanceError as error:
                raise NativeStateError(
                    "the Instance directory already contains unrelated material"
                ) from error
    if not root.parent.exists():
        # The product owns its application directory (".../OC"); creating it
        # owner-only means a group-writable profile directory above it (a
        # common umask 002 default) is never the Instance's trust boundary.
        root.parent.mkdir(mode=0o700, parents=True)
    try:
        initialize_instance(root, target="local", instance_id=instance_id,
                            created_at=created_at, apply=True)
    except InstanceError as error:
        raise NativeStateError(str(error)) from error
    for relative in DATA_DIRECTORIES:
        path = root
        for part in Path(relative).parts:
            path = path / part
            ensure_private_directory(path)
    created_secrets = _ensure_secrets(root)
    if existing is None:
        chosen_oc = _choose_port(oc_port, set())
        chosen_workbench = _choose_port(workbench_port, {chosen_oc})
        existing = Placement(
            instance_id=instance_id,
            oc_port=chosen_oc,
            workbench_port=chosen_workbench,
            official_home=official_home.rstrip("/"),
            handoff_public_key_b64=handoff_public_key_b64,
            created_at=created_at,
        )
        write_private_json(root / "config" / CONFIG_FILE, existing.document())
    record_native_runtime(root, release_id)
    from storage.providers.local import LocalContentConfig, LocalContentStore
    try:
        LocalContentStore(LocalContentConfig(root / "data" / "oc" / "content")).initialize()
    except (OSError, RuntimeError, ValueError) as error:
        raise NativeStateError("local content storage cannot be initialized") from error
    return {
        "instance_id": existing.instance_id,
        "origin": existing.origin,
        "workbench_origin": existing.workbench_origin,
        "secrets_created": created_secrets,
    }


__all__ = [
    "CONFIG_FILE", "DEFAULT_OC_PORT", "DEFAULT_WORKBENCH_PORT", "NativeStateError",
    "Placement", "SECRET_NAMES", "default_root", "ensure_private_directory", "free_port",
    "initialize", "is_initialized", "load_placement", "load_secrets", "port_available",
    "read_private_json", "write_private_json",
]
