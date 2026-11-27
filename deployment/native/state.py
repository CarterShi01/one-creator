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
import ipaddress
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

from deployment import portable
from deployment.instance import (
    InstanceError, initialize_instance, inspect_instance, record_native_runtime,
)

CONFIG_FILE = "native.json"
CONFIG_SCHEMA_V1 = "contextoctopus.native-config/1"
CONFIG_SCHEMA_V2 = "contextoctopus.native-config/2"
CONFIG_SCHEMA_V3 = "contextoctopus.native-config/3"
CONFIG_SCHEMA = "contextoctopus.native-config/4"
SECRETS_FILE = "native-secrets.json"
SECRETS_SCHEMA = "contextoctopus.native-secrets/1"
DEFAULT_OC_PORT = 8787
#: Public HTTPS port of a private-cloud placement (served by the bundled edge).
PUBLIC_PORT = 443
SECRET_NAMES = (
    "OC_ACCOUNT_SESSION_SECRET",
)
#: Secrets an earlier runtime created for services it no longer runs. They stay
#: in the secrets file untouched and are never handed to a service.
RETIRED_SECRET_NAMES = frozenset({
    "OC_OMNIGENT_MACHINE_CLIENT_SECRET",
    "OC_OMNIGENT_OIDC_CLIENT_SECRET",
    "OC_OMNIGENT_OIDC_COOKIE_SECRET",
    "OC_OIDC_SIGNING_PRIVATE_KEY_B64",
    "OC_AUTOMATION_TEAM_TOKEN",
    # The old Panel sign-in handoff (/v1/account/identity-session) is gone.
    "OC_IDENTITY_ASSERTION_SECRET",
})
DATA_DIRECTORIES = (
    "data/oc",
    "data/oc/content",
    "data/edge",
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


def normalize_public_host(value: str) -> str:
    """Validate the address a private-cloud OC is reached at.

    Either the server's public IPv4 address (the edge obtains an IP-address
    certificate) or a DNS name the person pointed at the server.  Loopback,
    private and link-local addresses cannot receive a public certificate.
    """
    host = str(value or "").strip().lower().rstrip(".")
    if not host or len(host) > 253 or any(char in host for char in "/:@?#[] \t"):
        raise NativeStateError("公网地址必须是服务器的公网 IP 或一个域名（不含 https:// 和端口）。")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        try:
            ascii_host = host.encode("idna").decode("ascii")
        except UnicodeError as error:
            raise NativeStateError("域名格式不正确。") from error
        labels = ascii_host.split(".")
        if (len(ascii_host) > 253 or len(labels) < 2 or labels[-1].isdigit()
                or ascii_host.endswith((".local", ".localhost", ".internal"))
                or not all(re.fullmatch(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?", label)
                           for label in labels)):
            raise NativeStateError("域名格式不正确。")
        return ascii_host
    if address.version != 4 or not address.is_global or address.is_multicast:
        raise NativeStateError("这不是一个公网 IPv4 地址，无法为它申请 HTTPS 证书。")
    return str(address)


def normalize_edge_bind_address(value: str) -> str:
    """Validate one concrete host interface used by the bundled edge.

    Cloud VMs are commonly behind NAT and may also run Tailscale Serve on its
    own interface.  Binding the edge to the VM's real IPv4 interface avoids
    stealing unrelated interface-specific listeners while remaining reachable
    through the cloud public address.
    """
    try:
        address = ipaddress.ip_address(str(value or "").strip())
    except ValueError as error:
        raise NativeStateError("HTTPS 监听地址必须是这台服务器的 IPv4 地址。") from error
    if (address.version != 4 or address.is_unspecified or address.is_loopback
            or address.is_link_local or address.is_multicast):
        raise NativeStateError("HTTPS 监听地址必须是这台服务器的非回环 IPv4 地址。")
    return str(address)


def host_is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


@dataclass(frozen=True, slots=True)
class Placement:
    """Where one native Instance listens and how it is reached.

    The services always listen on loopback.  A *local* placement is reached
    there and nowhere else.  A *private-cloud* placement additionally names
    ``public_host``; the bundled edge terminates HTTPS for it on 443.
    """

    instance_id: str
    oc_port: int
    official_home: str
    handoff_public_key_b64: str
    created_at: str
    public_host: str | None = None
    edge_bind_address: str | None = None

    @property
    def local_origin(self) -> str:
        return f"http://127.0.0.1:{self.oc_port}"

    @property
    def public(self) -> bool:
        return self.public_host is not None

    @property
    def target(self) -> str:
        return "private-cloud" if self.public else "local"

    @property
    def origin(self) -> str:
        return f"https://{self.public_host}" if self.public else self.local_origin

    def document(self) -> dict[str, Any]:
        return {
            "schema": CONFIG_SCHEMA,
            "instance_id": self.instance_id,
            "oc_port": self.oc_port,
            "official_home": self.official_home,
            "handoff_public_key_b64": self.handoff_public_key_b64,
            "created_at": self.created_at,
            "public_host": self.public_host,
            "edge_bind_address": self.edge_bind_address,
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


def ensure_private_directory(path: Path, *, restrict_owned: bool = False) -> None:
    if not path.exists() and not path.is_symlink():
        path.mkdir(mode=0o700, parents=False)
    elif restrict_owned:
        try:
            info = path.lstat()
        except OSError as error:
            raise NativeStateError("Instance directory is missing") from error
        # Older product versions created a few exact runtime-owned
        # directories with the process umask (typically 0755).  Tighten only
        # a real directory owned by this Instance user; links and foreign
        # ownership still fail closed in _check_private_directory below.
        if portable.owned_directory(info) and not portable.private_directory(info):
            portable.restrict(path, 0o700)
    _check_private_directory(path)


def ensure_runtime_directories(root: Path) -> None:
    """Create newly introduced private data directories on every version.

    ``initialize`` owns first install, but an existing Instance must also gain
    directories introduced by a later runtime before its child processes are
    described or started.
    """
    _check_private_directory(root)
    for relative in DATA_DIRECTORIES:
        path = root
        for part in Path(relative).parts:
            path = path / part
            ensure_private_directory(path, restrict_owned=True)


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
    """Return the service secrets; retired ones stay on disk but are not served."""
    path = root / "config" / SECRETS_FILE
    document = read_private_json(path)
    environment = document.get("environment")
    if (document.get("schema") == SECRETS_SCHEMA and isinstance(environment, dict)
            and environment and set(environment) <= set(SECRET_NAMES) | RETIRED_SECRET_NAMES
            and not set(SECRET_NAMES) <= set(environment)):
        # An Instance created by an earlier runtime: a newer runtime may need
        # a secret that did not exist then.  Existing secrets never change.
        environment = {**environment, **{name: _new_secret(name) for name in SECRET_NAMES
                                         if name not in environment}}
        document = {**document, "environment": environment}
        write_private_json(path, document)
    if (document.get("schema") != SECRETS_SCHEMA or not isinstance(environment, dict)
            or set(environment) - RETIRED_SECRET_NAMES != set(SECRET_NAMES)
            or any(not isinstance(environment[name], str) or len(environment[name]) < 48
                   or not environment[name].isascii() for name in SECRET_NAMES)):
        raise NativeStateError("native secrets are invalid")
    return {name: environment[name] for name in SECRET_NAMES}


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
    """Read the placement; files from earlier runtimes load without rewriting.

    Schemas 1-3 also carried the retired Workbench port and host. They are
    validated as before and then dropped; the file is rewritten in the current
    schema only when the placement itself changes.
    """
    document = read_private_json(root / "config" / CONFIG_FILE)
    fields = {"schema", "instance_id", "oc_port", "official_home",
              "handoff_public_key_b64", "created_at", "public_host", "edge_bind_address"}
    v1_fields = fields - {"edge_bind_address"} | {"workbench_port"}
    v2_fields = v1_fields | {"public_workbench_host"}
    v3_fields = v2_fields | {"edge_bind_address"}
    schema = document.get("schema")
    if schema == CONFIG_SCHEMA_V1 and set(document) == v1_fields:
        document = {**document, "edge_bind_address": None}
    elif schema in {CONFIG_SCHEMA_V2, CONFIG_SCHEMA_V3} and set(document) == (
            v2_fields if schema == CONFIG_SCHEMA_V2 else v3_fields):
        document = {"edge_bind_address": None, **document}
    elif schema != CONFIG_SCHEMA or set(document) != fields:
        raise NativeStateError("native placement is invalid")
    if "workbench_port" in document:
        value = document["workbench_port"]
        if type(value) is not int or not 1024 <= value <= 65535:
            raise NativeStateError("native placement port is invalid")
    document = {key: value for key, value in document.items() if key in fields}
    if document["public_host"] is not None and (
            not isinstance(document["public_host"], str)
            or normalize_public_host(document["public_host"]) != document["public_host"]):
        raise NativeStateError("native public address is invalid")
    if document["edge_bind_address"] is not None and (
            document["public_host"] is None
            or not isinstance(document["edge_bind_address"], str)
            or normalize_edge_bind_address(document["edge_bind_address"])
            != document["edge_bind_address"]):
        raise NativeStateError("native HTTPS bind address is invalid")
    if type(document["oc_port"]) is not int or not 1024 <= document["oc_port"] <= 65535:
        raise NativeStateError("native placement port is invalid")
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
    instance_id: str | None = None,
    public_host: str | None = None,
    edge_bind_address: str | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Create (or idempotently reconcile) one native Instance."""
    if not root.is_absolute():
        raise NativeStateError("Instance root must be absolute")
    _validate_public_key(handoff_public_key_b64)
    if not official_home.startswith("https://"):
        raise NativeStateError("official Home must be HTTPS")
    created_at = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    if public_host is not None:
        public_host = normalize_public_host(public_host)
    if edge_bind_address is not None:
        edge_bind_address = normalize_edge_bind_address(edge_bind_address)
        if public_host is None:
            raise NativeStateError("只有公网 OC 才能指定 HTTPS 监听地址。")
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
        initialize_instance(
            root, instance_id=instance_id, created_at=created_at, apply=True,
            target=(existing.target if existing is not None
                    else "private-cloud" if public_host else "local"))
    except InstanceError as error:
        raise NativeStateError(str(error)) from error
    ensure_runtime_directories(root)
    created_secrets = _ensure_secrets(root)
    if existing is None:
        chosen_oc = _choose_port(oc_port, set())
        existing = Placement(
            instance_id=instance_id,
            oc_port=chosen_oc,
            official_home=official_home.rstrip("/"),
            handoff_public_key_b64=handoff_public_key_b64,
            created_at=created_at,
            public_host=public_host,
            edge_bind_address=edge_bind_address,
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
        "secrets_created": created_secrets,
    }


def set_public_host(
    root: Path,
    public_host: str | None,
    *,
    edge_bind_address: str | None = None,
) -> Placement:
    """Change how the Instance is reached; takes effect at the next start.

    ``None`` makes it local-only again.  Every address the product hands out
    (sign-in, MCP authorization) follows this value, so Agents connected
    through the previous address must be connected again.
    """
    from dataclasses import replace
    from deployment.instance import set_native_target

    current = load_placement(root)
    normalized = None if public_host is None else normalize_public_host(public_host)
    if normalized is None:
        bind_address = None
    else:
        bind_address = (normalize_edge_bind_address(edge_bind_address)
                        if edge_bind_address is not None else current.edge_bind_address)
    updated = replace(current, public_host=normalized, edge_bind_address=bind_address)
    # An earlier-schema file is rewritten once its placement actually changes.
    if updated != current:
        write_private_json(root / "config" / CONFIG_FILE, updated.document())
    set_native_target(root, updated.target)
    return updated


__all__ = [
    "CONFIG_FILE", "CONFIG_SCHEMA", "CONFIG_SCHEMA_V1", "CONFIG_SCHEMA_V2", "CONFIG_SCHEMA_V3",
    "DEFAULT_OC_PORT", "NativeStateError",
    "PUBLIC_PORT", "Placement", "RETIRED_SECRET_NAMES", "SECRET_NAMES", "default_root",
    "ensure_private_directory", "free_port", "host_is_ip", "initialize", "is_initialized",
    "normalize_edge_bind_address",
    "load_placement", "load_secrets", "normalize_public_host", "port_available",
    "read_private_json", "set_public_host", "write_private_json",
]
