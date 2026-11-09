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
from cryptography.hazmat.primitives.asymmetric import rsa

from deployment import portable
from deployment.instance import (
    InstanceError, initialize_instance, inspect_instance, record_native_runtime,
)

CONFIG_FILE = "native.json"
CONFIG_SCHEMA_V1 = "contextoctopus.native-config/1"
CONFIG_SCHEMA_V2 = "contextoctopus.native-config/2"
CONFIG_SCHEMA = "contextoctopus.native-config/3"
SECRETS_FILE = "native-secrets.json"
SECRETS_SCHEMA = "contextoctopus.native-secrets/1"
DEFAULT_OC_PORT = 8787
DEFAULT_WORKBENCH_PORT = 6767
#: Public HTTPS ports of a private-cloud placement (served by the bundled edge).
PUBLIC_PORT = 443
PUBLIC_WORKBENCH_PORT = 8443
SECRET_NAMES = (
    "OC_ACCOUNT_SESSION_SECRET",
    "OC_IDENTITY_ASSERTION_SECRET",
    "OC_OMNIGENT_MACHINE_CLIENT_SECRET",
    "OC_OMNIGENT_OIDC_CLIENT_SECRET",
    "OC_OMNIGENT_OIDC_COOKIE_SECRET",
    "OC_OIDC_SIGNING_PRIVATE_KEY_B64",
    # Workload secret shared by OC App and the automation worker only: the
    # worker reads the managed Team through OC App with it and nothing else.
    "OC_AUTOMATION_TEAM_TOKEN",
)
DATA_DIRECTORIES = (
    "data/oc",
    "data/oc/content",
    "data/omnigent",
    "data/omnigent/data",
    "data/omnigent/home",
    "data/prefect",
    "data/prefect/server",
    "data/prefect/server/.prefect",
    "data/prefect/worker",
    "data/prefect/worker/.prefect",
    "data/prefect/worker/results",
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
        if (len(labels) < 2 or labels[-1].isdigit()
                or ascii_host.endswith((".local", ".localhost", ".internal"))
                or not all(re.fullmatch(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?", label)
                           for label in labels)):
            raise NativeStateError("域名格式不正确。")
        return ascii_host
    if address.version != 4 or not address.is_global:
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
    ``public_host``; the bundled edge terminates HTTPS for it on 443 (OC) and,
    by default, 8443 (Workbench). A host that already owns 8443 may provide a
    distinct ``public_workbench_host``; Caddy then serves both DNS names on
    443. This is one edge process and one OC, not a second authority.
    """

    instance_id: str
    oc_port: int
    workbench_port: int
    official_home: str
    handoff_public_key_b64: str
    created_at: str
    public_host: str | None = None
    public_workbench_host: str | None = None
    edge_bind_address: str | None = None

    @property
    def local_origin(self) -> str:
        return f"http://127.0.0.1:{self.oc_port}"

    @property
    def local_workbench_origin(self) -> str:
        return f"http://127.0.0.1:{self.workbench_port}"

    @property
    def public(self) -> bool:
        return self.public_host is not None

    @property
    def target(self) -> str:
        return "private-cloud" if self.public else "local"

    @property
    def origin(self) -> str:
        return f"https://{self.public_host}" if self.public else self.local_origin

    @property
    def workbench_origin(self) -> str:
        if self.public:
            if self.public_workbench_host:
                return f"https://{self.public_workbench_host}"
            return f"https://{self.public_host}:{PUBLIC_WORKBENCH_PORT}"
        return self.local_workbench_origin

    def document(self) -> dict[str, Any]:
        return {
            "schema": CONFIG_SCHEMA,
            "instance_id": self.instance_id,
            "oc_port": self.oc_port,
            "workbench_port": self.workbench_port,
            "official_home": self.official_home,
            "handoff_public_key_b64": self.handoff_public_key_b64,
            "created_at": self.created_at,
            "public_host": self.public_host,
            "public_workbench_host": self.public_workbench_host,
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
    path = root / "config" / SECRETS_FILE
    document = read_private_json(path)
    environment = document.get("environment")
    if (document.get("schema") == SECRETS_SCHEMA and isinstance(environment, dict)
            and environment and set(environment) < set(SECRET_NAMES)):
        # An Instance created by an earlier runtime: a newer runtime may need
        # a secret that did not exist then.  Existing secrets never change.
        environment = {**environment, **{name: _new_secret(name) for name in SECRET_NAMES
                                         if name not in environment}}
        document = {**document, "environment": environment}
        write_private_json(path, document)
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
    v1_fields = {"schema", "instance_id", "oc_port", "workbench_port", "official_home",
                 "handoff_public_key_b64", "created_at", "public_host"}
    v2_fields = {*v1_fields, "public_workbench_host"}
    fields = {*v2_fields, "edge_bind_address"}
    schema = document.get("schema")
    if schema == CONFIG_SCHEMA_V1 and set(document) == v1_fields:
        document = {**document, "schema": CONFIG_SCHEMA, "public_workbench_host": None,
                    "edge_bind_address": None}
    elif schema == CONFIG_SCHEMA_V2 and set(document) == v2_fields:
        document = {**document, "schema": CONFIG_SCHEMA, "edge_bind_address": None}
    elif schema != CONFIG_SCHEMA or set(document) != fields:
        raise NativeStateError("native placement is invalid")
    if document["public_host"] is not None and (
            not isinstance(document["public_host"], str)
            or normalize_public_host(document["public_host"]) != document["public_host"]):
        raise NativeStateError("native public address is invalid")
    if document["public_workbench_host"] is not None and (
            document["public_host"] is None
            or not isinstance(document["public_workbench_host"], str)
            or normalize_public_host(document["public_workbench_host"])
            != document["public_workbench_host"]
            or document["public_workbench_host"] == document["public_host"]):
        raise NativeStateError("native Workbench public address is invalid")
    if document["edge_bind_address"] is not None and (
            document["public_host"] is None
            or not isinstance(document["edge_bind_address"], str)
            or normalize_edge_bind_address(document["edge_bind_address"])
            != document["edge_bind_address"]):
        raise NativeStateError("native HTTPS bind address is invalid")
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
    public_host: str | None = None,
    public_workbench_host: str | None = None,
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
    if public_workbench_host is not None:
        public_workbench_host = normalize_public_host(public_workbench_host)
        if public_host is None or public_workbench_host == public_host:
            raise NativeStateError("Workbench 公网域名必须和 OC 域名不同。")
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
        chosen_workbench = _choose_port(workbench_port, {chosen_oc})
        existing = Placement(
            instance_id=instance_id,
            oc_port=chosen_oc,
            workbench_port=chosen_workbench,
            official_home=official_home.rstrip("/"),
            handoff_public_key_b64=handoff_public_key_b64,
            created_at=created_at,
            public_host=public_host,
            public_workbench_host=public_workbench_host,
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
        "workbench_origin": existing.workbench_origin,
        "secrets_created": created_secrets,
    }


def set_public_host(
    root: Path,
    public_host: str | None,
    *,
    public_workbench_host: str | None = None,
    edge_bind_address: str | None = None,
) -> Placement:
    """Change how the Instance is reached; takes effect at the next start.

    ``None`` makes it local-only again.  Every address the product hands out
    (sign-in, Workbench single sign-on, MCP authorization) follows this value,
    so Agents connected through the previous address must be connected again.
    """
    from dataclasses import replace
    from deployment.instance import set_native_target

    current = load_placement(root)
    normalized = None if public_host is None else normalize_public_host(public_host)
    if normalized is None:
        workbench = None
        bind_address = None
    elif public_workbench_host is not None:
        workbench = normalize_public_host(public_workbench_host)
        if workbench == normalized:
            raise NativeStateError("Workbench 公网域名必须和 OC 域名不同。")
    else:
        # Preserve an explicitly configured Workbench host only while the main
        # address itself is unchanged. Moving the OC cannot silently carry an
        # unrelated DNS name into the new placement.
        workbench = current.public_workbench_host if normalized == current.public_host else None
    if normalized is not None:
        bind_address = (normalize_edge_bind_address(edge_bind_address)
                        if edge_bind_address is not None else current.edge_bind_address)
    updated = replace(current, public_host=normalized, public_workbench_host=workbench,
                      edge_bind_address=bind_address)
    if updated != current:
        write_private_json(root / "config" / CONFIG_FILE, updated.document())
    set_native_target(root, updated.target)
    return updated


__all__ = [
    "CONFIG_FILE", "CONFIG_SCHEMA", "CONFIG_SCHEMA_V1", "CONFIG_SCHEMA_V2",
    "DEFAULT_OC_PORT", "DEFAULT_WORKBENCH_PORT", "NativeStateError",
    "PUBLIC_PORT", "PUBLIC_WORKBENCH_PORT", "Placement", "SECRET_NAMES", "default_root",
    "ensure_private_directory", "free_port", "host_is_ip", "initialize", "is_initialized",
    "normalize_edge_bind_address",
    "load_placement", "load_secrets", "normalize_public_host", "port_available",
    "read_private_json", "set_public_host", "write_private_json",
]
