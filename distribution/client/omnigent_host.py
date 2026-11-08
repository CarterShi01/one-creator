"""OC-owned lifecycle wrapper for the upstream Omnigent Host CLI.

OC pins and operates the executable, but it never reads or rewrites Omnigent's
login tokens, daemon registry, service definition, or session state.  Every
runtime action goes through the public upstream CLI so the authority boundary
stays explicit and upgrades remain reversible.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Sequence
from urllib.parse import urlsplit, urlunsplit

from .agent_mcp_environment import SERVICE_UNIT as AGENT_MCP_SERVICE_UNIT
from .agent_mcp_environment import resolve as resolve_agent_mcp
from .agent_mcp_environment import summary as agent_mcp_summary
from .connection import ConnectionRegistry
from .state.layout import atomic_private_write
from hands.adapters import adapter, adapters


UPSTREAM_REPOSITORY = "https://github.com/omnigent-ai/omnigent.git"
UPSTREAM_COMMIT = "fc89a3ba3c4698a7d742343b443a7b2bdc01120a"
UPSTREAM_REQUIREMENT = f"git+{UPSTREAM_REPOSITORY}@{UPSTREAM_COMMIT}"
RECEIPT_SCHEMA = "oc.omnigent-host-install/1"
CONFIG_SCHEMA = "oc.omnigent-host-config/1"
_MACHINE_REF = re.compile(r"^machine://[a-z0-9][a-z0-9._-]{0,127}$")
_HOST_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,255}$")
_MAX_OC_RESPONSE_BYTES = 256 * 1024
_MAX_STATUS_BYTES = 2 * 1024 * 1024


def _validated_runtime_wheel(value: str | Path) -> tuple[Path, str]:
    """Validate the OC release wheel before handing it to ``uv``."""
    candidate = Path(value).expanduser()
    if candidate.is_symlink():
        raise ValueError("invalid Omnigent runtime wheel")
    path = candidate.resolve(strict=True)
    if not path.is_file() or path.suffix != ".whl":
        raise ValueError("invalid Omnigent runtime wheel")
    try:
        with zipfile.ZipFile(path) as archive:
            metadata_names = [
                name for name in archive.namelist()
                if name.endswith(".dist-info/METADATA")
            ]
            if len(metadata_names) != 1:
                raise ValueError("runtime wheel has invalid metadata")
            metadata = archive.read(metadata_names[0]).decode("utf-8")
    except (OSError, UnicodeDecodeError, zipfile.BadZipFile, KeyError) as error:
        raise ValueError("runtime wheel is unreadable") from error
    fields = dict(
        line.split(":", 1) for line in metadata.splitlines()
        if ":" in line and line.split(":", 1)[0] in {"Name", "Version"}
    )
    if fields.get("Name", "").strip().lower() != "omnigent" or fields.get(
        "Version", ""
    ).strip() != "0.14.0":
        raise ValueError("runtime wheel does not match the locked Omnigent package")
    return path, hashlib.sha256(path.read_bytes()).hexdigest()

# Public OC agent names map to the pinned runtime's native terminal entrypoints.
# Keep this allow-list explicit: Provider inventory is remote input and must
# never become an executable subcommand by string interpolation.
MANAGED_AGENT_ENTRYPOINTS = {
    name: row.entrypoint for row in adapters() if row.strategy == "native"
    for name in {row.id, row.name, *row.aliases}
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def normalize_server_url(value: str) -> str:
    """Validate a remote Server URL without accepting embedded credentials."""
    candidate = value.strip()
    parsed = urlsplit(candidate)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Omnigent Server must be an absolute http(s) URL")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Omnigent Server URL must not contain credentials")
    if parsed.query or parsed.fragment:
        raise ValueError("Omnigent Server URL must not contain query or fragment")
    path = parsed.path.rstrip("/")
    return urlunsplit((parsed.scheme, parsed.netloc, path, "", ""))


def _read_json(path: Path, *, schema: str) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if value.get("schema") != schema:
        raise ValueError(f"unsupported state schema in {path}")
    return value


def read_agent_extras(path: Path) -> list[str]:
    """Only declared optional dependencies may survive package convergence."""
    if path.is_symlink():
        raise ValueError("Agent extras receipt must not be a symlink")
    if not path.exists():
        return []
    if not path.is_file() or path.stat().st_size > 16384:
        raise ValueError("Invalid Agent extras receipt")
    desired = _read_json(path, schema="oc.agent-extras/1")
    extras = desired.get("extras")
    known = {extra for item in adapters() for extra in item.extras}
    if not isinstance(extras, list) or any(not isinstance(x, str) or x not in known for x in extras):
        raise ValueError("Unknown desired Agent extras; refusing package convergence")
    return sorted(set(extras))


def _write_json(path: Path, value: dict) -> None:
    atomic_private_write(
        path,
        (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode(),
    )


def load_server(config_path: Path, explicit: str | None = None) -> str:
    if explicit:
        return normalize_server_url(explicit)
    environment = os.environ.get("OC_OMNIGENT_SERVER_URL", "").strip()
    if environment:
        return normalize_server_url(environment)
    if config_path.is_file():
        value = _read_json(config_path, schema=CONFIG_SCHEMA)
        server = str(value.get("server_url") or "")
        if server:
            return normalize_server_url(server)
    raise ValueError(
        "OC runtime is not configured; run `oc connect` first"
    )


def save_server(config_path: Path, server: str) -> str:
    normalized = normalize_server_url(server)
    _write_json(
        config_path,
        {"schema": CONFIG_SCHEMA, "server_url": normalized, "updated_at": _now()},
    )
    return normalized


def normalize_machine_ref(value: str) -> str:
    selected = str(value or "").strip()
    if not _MACHINE_REF.fullmatch(selected):
        raise ValueError("OC Machine must be an explicit machine:// ref")
    return selected


def host_ref_from_status(raw: str, *, server: str) -> str:
    """Extract exactly one Host id from upstream's public JSON status."""
    if len(raw.encode()) > _MAX_STATUS_BYTES:
        raise RuntimeError("Omnigent Host status exceeded the OC bound")
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as error:
        raise RuntimeError("Omnigent Host status returned invalid JSON") from error
    daemons = value.get("daemons") if isinstance(value, dict) else None
    if not isinstance(daemons, list):
        raise RuntimeError("Omnigent Host status has an unsupported shape")
    if len(daemons) > 200:
        raise RuntimeError("Omnigent Host status has too many daemon rows")
    selected_server = normalize_server_url(server)
    matches: list[str] = []
    for item in daemons:
        if not isinstance(item, dict):
            continue
        try:
            item_server = normalize_server_url(str(item.get("server_url") or ""))
        except ValueError:
            continue
        host_ref = str(item.get("host_id") or "").strip()
        if item_server == selected_server and _HOST_REF.fullmatch(host_ref):
            matches.append(host_ref)
    unique = sorted(set(matches))
    if len(unique) != 1:
        raise RuntimeError(
            "Omnigent Host status did not identify exactly one Host for the selected Server"
        )
    return unique[0]


def _safe_status(raw: str, *, include_sessions: bool) -> dict:
    """Project upstream status without titles, workspaces, logs or error bodies."""
    if len(raw.encode()) > _MAX_STATUS_BYTES:
        raise RuntimeError("Omnigent Host status exceeded the OC bound")
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as error:
        raise RuntimeError("Omnigent Host status returned invalid JSON") from error
    rows = value.get("daemons") if isinstance(value, dict) else None
    if not isinstance(rows, list) or len(rows) > 200:
        raise RuntimeError("Omnigent Host status has an unsupported shape")
    result = []
    for raw_daemon in rows:
        if not isinstance(raw_daemon, dict):
            continue
        daemon = {
            key: raw_daemon.get(key)
            for key in (
                "mode", "server_url", "pid", "process",
                "host_id", "host_status",
            )
            if key in raw_daemon and (
                isinstance(raw_daemon.get(key), (str, int, bool))
                or raw_daemon.get(key) is None
            )
        }
        if raw_daemon.get("error"):
            daemon["error"] = "upstream_status_error"
        if include_sessions:
            sessions = raw_daemon.get("sessions")
            if not isinstance(sessions, list) or len(sessions) > 200:
                raise RuntimeError("Omnigent Host Session status has an unsupported shape")
            daemon["sessions"] = [{
                key: item.get(key)
                for key in (
                    "id", "session_id", "runner_id", "host_id", "status",
                    "runner_online", "host_online", "archived",
                )
                if key in item and (
                    isinstance(item.get(key), (str, int, bool))
                    or item.get(key) is None
                )
            } for item in sessions if isinstance(item, dict)]
        result.append(daemon)
    return {"daemons": result}


def _print_human_status(value: dict, *, include_sessions: bool) -> None:
    """Render only the already-sanitized status projection for operators."""
    rows = value["daemons"]
    if not rows:
        print("No Omnigent Host daemons.")
        return
    for index, daemon in enumerate(rows, start=1):
        fields = [
            f"host={daemon.get('host_id') or '-'}",
            f"server={daemon.get('server_url') or '-'}",
            f"process={daemon.get('process') or '-'}",
            f"status={daemon.get('host_status') or '-'}",
        ]
        if daemon.get("pid") is not None:
            fields.append(f"pid={daemon['pid']}")
        if daemon.get("mode") is not None:
            fields.append(f"mode={daemon['mode']}")
        if daemon.get("error"):
            fields.append("error=upstream_status_error")
        print(f"Host {index}: " + " ".join(fields))
        if include_sessions:
            for session in daemon.get("sessions", []):
                session_id = session.get("id") or session.get("session_id") or "-"
                runner_id = session.get("runner_id") or "-"
                status = session.get("status") or "-"
                print(f"  Session {session_id}: runner={runner_id} status={status}")


OcTransport = Callable[[urllib.request.Request, float], tuple[int, bytes]]


def _oc_transport(request: urllib.request.Request, timeout: float) -> tuple[int, bytes]:
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - registry URL is validated
        return int(response.status), response.read(_MAX_OC_RESPONSE_BYTES + 1)


def link_runtime_host(provider_host_ref: str, machine_ref: str, *,
                      client_root: Path | None = None,
                      transport: OcTransport = _oc_transport) -> dict:
    """Write the explicit Host/Machine relationship through OC's narrow API.

    The OC client-device credential is read directly from its private file.
    Environment tokens are deliberately ignored so an Omnigent bearer can
    never be forwarded to OC App by accident.
    """
    if not _HOST_REF.fullmatch(provider_host_ref):
        raise ValueError("Omnigent Host id is invalid")
    selected_machine = normalize_machine_ref(machine_ref)
    registry = ConnectionRegistry.resolve(client_root)
    endpoint = registry.endpoint(allow_environment=False) + "/v1/hands/host-links"
    token = registry.token(
        "client-device", allow_legacy=False, allow_environment=False,
    )
    body = json.dumps({
        "provider_host_ref": provider_host_ref,
        "machine_ref": selected_machine,
    }, ensure_ascii=False, separators=(",", ":")).encode()
    request = urllib.request.Request(endpoint, method="POST", data=body, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "one-creator-omnigent-host/1",
    })
    try:
        status, raw = transport(request, 10.0)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"OC App rejected the RuntimeHostLink (HTTP {error.code})") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise RuntimeError(f"OC App RuntimeHostLink is unavailable ({type(error).__name__})") from error
    if status < 200 or status >= 300:
        raise RuntimeError(f"OC App rejected the RuntimeHostLink (HTTP {status})")
    if len(raw) > _MAX_OC_RESPONSE_BYTES:
        raise RuntimeError("OC App RuntimeHostLink response exceeded its bound")
    try:
        result = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RuntimeError("OC App RuntimeHostLink returned invalid JSON") from error
    link = result.get("link") if isinstance(result, dict) else None
    if not isinstance(link, dict) or link.get("provider_host_ref") != provider_host_ref \
            or link.get("machine_ref") != selected_machine:
        raise RuntimeError("OC App RuntimeHostLink acknowledgement did not match the request")
    return result


def _archive_receipt(path: Path, *, removal: dict) -> Path:
    value = _read_json(path, schema=RECEIPT_SCHEMA)
    value.update({"activation": "removed", "removed_at": _now(), "removal": removal})
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archived = path.with_name(f"{path.name}.removed-{stamp}")
    _write_json(archived, value)
    path.unlink()
    return archived


Run = Callable[..., subprocess.CompletedProcess[str]]


@dataclass
class HostLifecycle:
    state_path: Path
    config_path: Path
    binary_override: str | None = None
    run: Run = subprocess.run
    runtime_linker: Callable[[str, str], dict] | None = None
    node_search_roots: tuple[Path, ...] | None = None
    #: Builds the OC MCP environment installer for this Host, so `leave` can
    #: take OC's own drop-in with it instead of orphaning a credential copy.
    agent_mcp: Callable[[], object] | None = None
    activation_observer: Callable[[str], None] | None = None

    def _binary(self, *, required: bool = True) -> str | None:
        selected = self.binary_override or shutil.which("omnigent") or shutil.which("omni")
        if selected is None and self.state_path.is_file():
            receipt = _read_json(self.state_path, schema=RECEIPT_SCHEMA)
            candidate = receipt.get("binary")
            if receipt.get("component") == "omnigent-host" and isinstance(candidate, str):
                path = Path(candidate)
                if path.is_absolute() and path.is_file() and os.access(path, os.X_OK):
                    selected = str(path)
        if selected is None and required:
            raise RuntimeError("Omnigent CLI is not installed; run `oc omnigent install`")
        return selected

    def _call(self, arguments: Sequence[str], *, check: bool = True,
              capture_output: bool = False,
              cwd: str | Path | None = None) -> subprocess.CompletedProcess[str]:
        binary = self._binary()
        assert binary is not None
        options = {"check": check, "text": True, "capture_output": capture_output}
        if cwd is not None:
            options["cwd"] = str(cwd)
        return self.run([binary, *arguments], **options)

    def _require_node(self) -> str:
        """Select Node 22+ and put that exact binary first in persisted PATH.

        An interactive shell can keep an older NVM version selected even when
        a suitable version is installed and already used by the Host service.
        Omnigent persists PATH during ``host enable``, so merely finding a
        newer binary is insufficient: its bin directory must lead PATH for the
        remainder of this lifecycle command.
        """

        candidates: list[str] = []
        current = shutil.which("node")
        if current:
            candidates.append(current)
        roots = self.node_search_roots
        if roots is None:
            roots = (Path.home() / ".nvm" / "versions" / "node",)
        discovered: list[tuple[tuple[int, ...], str]] = []
        for root in roots:
            try:
                versions = tuple(root.iterdir())
            except OSError:
                continue
            for version_dir in versions:
                match = re.fullmatch(r"v?(\d+(?:\.\d+){0,3})", version_dir.name)
                node = version_dir / "bin" / "node"
                if not match or not node.is_file() or not os.access(node, os.X_OK):
                    continue
                version = tuple(int(part) for part in match.group(1).split("."))
                discovered.append((version, str(node)))
        candidates.extend(path for _, path in sorted(discovered, reverse=True))

        observed: list[str] = []
        for node in dict.fromkeys(candidates):
            try:
                raw = self.run(
                    [node, "--version"], check=True, text=True, capture_output=True,
                ).stdout.strip()
                major = int(raw.removeprefix("v").split(".", 1)[0])
            except (OSError, ValueError, subprocess.CalledProcessError):
                continue
            observed.append(raw or "unknown")
            if major < 22:
                continue
            node_dir = str(Path(node).resolve().parent)
            path_parts = [part for part in os.environ.get("PATH", "").split(os.pathsep)
                          if part and part != node_dir]
            os.environ["PATH"] = os.pathsep.join((node_dir, *path_parts))
            return raw

        if observed:
            raise RuntimeError(
                "Omnigent Host requires Node.js 22 or newer; found " + observed[0]
            )
        raise RuntimeError("Node.js 22 or newer is required by Omnigent Host")

    def current_host_ref(self, server: str | None = None) -> str:
        """Resolve the one local Host used for the configured OC runtime."""
        selected = load_server(self.config_path, server)
        status = self._call(
            ["host", "status", "--server", selected, "--json"],
            capture_output=True,
        )
        return host_ref_from_status(status.stdout, server=selected)

    def install(self, *, source: str | None = None, wheel: str | None = None,
                force: bool = False) -> None:
        previous: dict = {}
        if self.state_path.is_file():
            previous = _read_json(self.state_path, schema=RECEIPT_SCHEMA)
            if previous.get("component") != "omnigent-host":
                raise ValueError("existing Omnigent receipt is not owned by the Host component")
        uv = shutil.which("uv")
        if uv is None:
            raise RuntimeError("uv is required to install the pinned Omnigent Host")
        self._require_node()
        package = UPSTREAM_REQUIREMENT
        source_kind = "git"
        artifact_sha256: str | None = None
        extras_path = self.state_path.parent / "agent-extras.json"
        extras = read_agent_extras(extras_path)
        if extras:
            package = f"omnigent[{','.join(extras)}] @ {UPSTREAM_REQUIREMENT}"
        if source and wheel:
            raise ValueError("choose either a local source tree or the OC runtime wheel")
        if wheel:
            selected_wheel, artifact_sha256 = _validated_runtime_wheel(wheel)
            package = selected_wheel.as_uri()
            if extras:
                package = f"omnigent[{','.join(sorted(extras))}] @ {package}"
            source_kind = "oc-runtime-wheel"
        elif source:
            selected = Path(source).expanduser().resolve()
            if not (selected / "pyproject.toml").is_file():
                raise ValueError(f"invalid Omnigent source tree: {selected}")
            marker_path = selected / ".oc-source.json"
            marker: dict = {}
            if marker_path.is_file() and not marker_path.is_symlink():
                marker = json.loads(marker_path.read_text(encoding="utf-8"))
            head = self.run(
                ["git", "-C", str(selected), "rev-parse", "HEAD"],
                check=True,
                text=True,
                capture_output=True,
            ).stdout.strip()
            if head != UPSTREAM_COMMIT:
                raise ValueError(
                    f"local Omnigent source is {head or 'unknown'}, expected {UPSTREAM_COMMIT}"
                )
            materialized = (
                marker.get("schema") == "oc.materialized-source/1"
                and marker.get("id") == "omnigent"
                and marker.get("commit") == UPSTREAM_COMMIT
                and isinstance(marker.get("materialization_key"), str)
            )
            if not materialized:
                dirty = self.run(
                    ["git", "-C", str(selected), "status", "--porcelain"],
                    check=True,
                    text=True,
                    capture_output=True,
                ).stdout.strip()
                if dirty:
                    raise ValueError("local Omnigent source tree is dirty")
            package = str(selected)
            if extras:
                package += f"[{','.join(sorted(extras))}]"
            source_kind = "materialized-patched-tree" if materialized else "locked-local-tree"
        command = [uv, "tool", "install", "--python", "3.12"]
        # A receipt proves OC owns the existing tool. Reinstalling the exact
        # locked source is therefore a safe idempotent convergence operation.
        if force or previous:
            command.append("--force")
        command.append(package)
        self.run(command, check=True, text=True)
        binary = self._binary(required=False)
        if binary is None:
            bin_dir = self.run(
                [uv, "tool", "dir", "--bin"], check=True, text=True, capture_output=True
            ).stdout.strip()
            for name in ("omnigent", "omni"):
                candidate = Path(bin_dir) / name
                if candidate.is_file():
                    binary = str(candidate)
                    break
        if binary is None:
            raise RuntimeError("uv installed Omnigent but its executable could not be located")
        # uv's bin directory may not be on PATH in the shell that just
        # bootstrapped OC. Continue this connection with the located executable.
        self.binary_override = binary
        version = self.run(
            [binary, "--version"], check=True, text=True, capture_output=True
        ).stdout.strip()
        receipt = {
                "schema": RECEIPT_SCHEMA,
                "component": "omnigent-host",
                # Package convergence must not silently turn a paired Host's
                # desired lifecycle state back to disabled.
                "activation": previous.get("activation", "disabled"),
                "upstream_repository": UPSTREAM_REPOSITORY,
                "upstream_commit": UPSTREAM_COMMIT,
                "source_kind": source_kind,
                "binary": binary,
                "reported_version": version,
                "installed_at": previous.get("installed_at", _now()),
                "updated_at": _now(),
            }
        if artifact_sha256:
            receipt["artifact_sha256"] = artifact_sha256
            receipt["artifact_path"] = str(selected_wheel)
        for field in (
            "link_state", "machine_ref", "provider_host_ref",
            "link_updated_at", "link_error_type",
        ):
            if field in previous:
                receipt[field] = previous[field]
        _write_json(self.state_path, receipt)

    def login(self, server: str) -> None:
        selected = save_server(self.config_path, server)
        self._call(["login", selected])

    def launch_agent(self, agent: str, agent_args: Sequence[str] = (), *,
                     workspace: str | Path | None = None) -> None:
        """Launch one OC-managed native Agent session on the connected runtime.

        The user-facing command is ``oc agent``.  The pinned Provider remains an
        implementation detail, and the saved server is passed explicitly so a
        missing or changed upstream default can never create a surprise local
        session.  Agent arguments are passed through, except for ``--server``:
        OC owns that routing choice after ``oc connect``.
        """
        selected_agent = str(agent or "").strip().lower()
        selected_adapter = adapter(selected_agent)
        if selected_adapter.modules:
            self.agent_runtime(["require", selected_adapter.name])
        forwarded = list(agent_args)
        if forwarded[:1] == ["--"]:
            forwarded = forwarded[1:]
        if any(value == "--server" or value.startswith("--server=") for value in forwarded):
            raise ValueError("OC owns the runtime address; run `oc connect` to change it")
        server = load_server(self.config_path)
        launch_root = None
        if workspace is not None:
            launch_root = Path(workspace).expanduser().resolve(strict=True)
            if not launch_root.is_dir():
                raise ValueError("OC Agent workspace must be a directory")
        command = [*selected_adapter.launch_arguments(), "--server", server, *forwarded]
        if launch_root is None:
            self._call(command)
        else:
            self._call(command, cwd=launch_root)

    def agent_runtime(self, arguments: Sequence[str]) -> None:
        """Run generic adapter operations inside the Provider's isolated environment."""
        binary = Path(self._binary()).resolve()
        interpreter = binary.parent / "python"
        if not interpreter.is_file():
            raise RuntimeError("Provider Python environment unavailable; use its supported installer")
        from . import agent_runtime
        self._require_node()
        self.run([str(interpreter), str(Path(agent_runtime.__file__)),
                  "--config", str(self.config_path), "--state", str(self.state_path),
                  *arguments], check=True, text=True)

    def connect(self, server: str, *, source: str | None = None,
                wheel: str | None = None,
                non_interactive: bool = False, machine_ref: str | None = None,
                preserve_existing: bool = False) -> None:
        """Compose public lifecycle verbs, never adopt/replace an unowned install.

        Local CLI scenes need no OC Project, Task, Runner or declared Machine.
        Machine links remain explicit, for placement in subsequent automation.
        Re-running connect retries activation/linking without stopping Sessions.
        """
        selected = normalize_server_url(server)
        machine = normalize_machine_ref(machine_ref) if machine_ref else None
        if self._binary(required=False) is None:
            self._require_node()
            print("1/3 安装 OC 运行组件（锁定版本）", flush=True)
            self.install(source=source, wheel=wheel)
        else:
            print("1/3 使用已有 OC 运行组件；不覆盖安装、不接管其文件", flush=True)
        # Upstream `host enable` terminates a live daemon before installing its
        # service. Inspect the PUBLIC status surface first; never use enable as
        # an idempotent reconnect or silently switch the per-user service target.
        status = self._call(["host", "status", "--all", "--json"], capture_output=True)
        observed = _safe_status(status.stdout, include_sessions=False)["daemons"]
        if any(row.get("process") not in {"online", "offline"} for row in observed):
            raise RuntimeError("Host 进程状态未知；不会自动安装服务或重启现场")
        live = [row for row in observed
                if row.get("process") == "online"]
        if live:
            matching = [row for row in live if row.get("server_url") == selected]
            if len(live) != 1 or len(matching) != 1:
                raise RuntimeError("已有其他运行中的 Host 连接；请使用它的服务地址，不会切换或重启现场")
            current = matching[0]
            provider_confirmed = (
                current.get("host_status") == "online" and not current.get("error")
            )
            if not provider_confirmed and not preserve_existing:
                raise RuntimeError("Host 进程正在运行，但服务端状态未确认；请检查登录和网络，不会自动重启")
            save_server(self.config_path, selected)
            if machine:
                self._link_machine(host_ref_from_status(status.stdout, server=selected), machine)
            if provider_confirmed:
                print("2/3 已有在线连接，保留登录和运行服务，不重复启动", flush=True)
            else:
                detail = (
                    "OC 已完成机器关联"
                    if machine else "运行真相请在 Cockpit 核对"
                )
                print(f"2/3 已保留现有 Host 进程；{detail}，未切换或重启", flush=True)
            self.status(selected)
            print("3/3 OC 接入已保留。进入项目目录运行 `oc agent <name>`；这里不会创建对话或 Task。")
            return
        self._require_node()
        if not non_interactive:
            print("2/3 登录 OC：请选择与 Cockpit 相同的账号", flush=True)
            self.login(selected)
        else:
            print("2/3 使用已有 OC 登录（不会复制其他机器的凭据）", flush=True)
        print("3/3 启动机器连接并读取状态", flush=True)
        self.pair(selected, non_interactive=non_interactive, machine_ref=machine)
        self.status(selected)
        print("已连接。进入项目目录运行 `oc agent pi`、`oc agent codex` 或 `oc agent claude`。")
        print("机器在线不等于 Agent 可用；未出现时请核对账号、Agent 登录和当前系统用户。")

    def pair(self, server: str, *, non_interactive: bool = False,
             machine_ref: str | None = None) -> None:
        # Upstream persists the current PATH into the systemd/launchd unit.
        # Re-check at activation time: install may have happened in another
        # shell whose Node selection was newer than today's environment.
        self._require_node()
        selected = save_server(self.config_path, server)
        machine = normalize_machine_ref(machine_ref) if machine_ref else None
        command = ["host", "enable", "--server", selected]
        if non_interactive:
            command.append("--non-interactive")
        self._call(command)
        if self.activation_observer is not None:
            self.activation_observer(selected)
        self._set_activation("enabled")
        if machine is None:
            return
        provider_host_ref: str | None = None
        try:
            status = self._call(
                ["host", "status", "--server", selected, "--json"],
                capture_output=True,
            )
            provider_host_ref = host_ref_from_status(status.stdout, server=selected)
            if self.runtime_linker is None:
                raise RuntimeError("OC RuntimeHostLink client is not configured")
            self.runtime_linker(provider_host_ref, machine)
        except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as error:
            self._set_link_state(
                "failed", machine_ref=machine, provider_host_ref=provider_host_ref,
                error_type=type(error).__name__,
            )
            raise RuntimeError(
                "Omnigent Host is enabled but its OC Machine link failed; "
                "inspect status and retry `oc omnigent pair --machine ...`"
            ) from error
        self._set_link_state(
            "linked", machine_ref=machine, provider_host_ref=provider_host_ref,
        )

    def start(self, server: str, *, non_interactive: bool = False,
              machine_ref: str | None = None) -> None:
        self.pair(server, non_interactive=non_interactive, machine_ref=machine_ref)

    def _link_machine(self, provider_host_ref: str, machine_ref: str) -> None:
        try:
            if self.runtime_linker is None:
                raise RuntimeError("OC RuntimeHostLink client is not configured")
            self.runtime_linker(provider_host_ref, machine_ref)
        except (OSError, RuntimeError, ValueError) as error:
            self._set_link_state("failed", machine_ref=machine_ref,
                                 provider_host_ref=provider_host_ref,
                                 error_type=type(error).__name__)
            raise RuntimeError("已有 Host 保持运行，但 OC Machine 关联失败；请检查权限、账号和 Machine 后重试 connect") from error
        self._set_link_state("linked", machine_ref=machine_ref, provider_host_ref=provider_host_ref)

    def stop(self, server: str, *, force: bool = False) -> None:
        command = ["host", "stop", "--server", server]
        if force:
            command.append("--force")
        self._call(command)
        self._call(["host", "disable"])
        self._set_activation("disabled")

    def restart(self, server: str, *, non_interactive: bool = False, force: bool = False) -> None:
        self.stop(server, force=force)
        self.start(server, non_interactive=non_interactive)

    def status(self, server: str | None, *, json_output: bool = False, sessions: bool = False) -> None:
        command = ["host", "status"]
        if server:
            command.extend(["--server", server])
        else:
            command.append("--all")
        if sessions:
            command.append("--sessions")
        # Always consume the machine-readable upstream form.  Upstream's human
        # status includes local log/workspace paths and Session titles, none of
        # which belong in OC's portable operator surface.
        command.append("--json")
        result = self._call(command, capture_output=True)
        safe = _safe_status(result.stdout, include_sessions=sessions)
        if json_output:
            print(json.dumps(
                safe,
                ensure_ascii=False, indent=2, sort_keys=True,
            ))
            return
        _print_human_status(safe, include_sessions=sessions)

    def logs(self, *, lines: int, follow: bool, list_only: bool) -> None:
        command = ["debug", "logs", "--type", "host", "--lines", str(lines)]
        if follow:
            command.append("--follow")
        if list_only:
            command.append("--list")
        self._call(command)

    def repair(self, *, source: str | None, wheel: str | None,
               server: str | None) -> None:
        self.install(source=source, wheel=wheel, force=True)
        if server:
            self.status(server, sessions=True)

    def _remove_agent_mcp(self) -> None:
        """Withdraw OC's MCP environment; a missing one is already withdrawn."""
        if self.agent_mcp is None:
            return
        try:
            self.agent_mcp().remove(restart=False)
        except (OSError, RuntimeError):
            # Removal is best-effort during uninstall: the service is going
            # away anyway, and a hard failure here would strand the receipt.
            pass

    def leave(self, server: str | None, *, force: bool = False) -> Path | None:
        # Never uninstall an unowned pre-existing tool.  The OC receipt is the
        # ownership proof, and upstream auth/data are deliberately preserved.
        if not self.state_path.is_file():
            raise RuntimeError("OC has no Omnigent Host install receipt; refusing to uninstall")
        if self._binary(required=False) is not None:
            if server:
                stop = ["host", "stop", "--server", server]
                if force:
                    stop.append("--force")
                self._call(stop, check=not force)
            self._call(["host", "disable"], check=False)
        # Upstream's disable only unlinks its own unit, so OC's drop-in and the
        # credential copy it points at have to be withdrawn here -- including
        # when the binary is already gone or --force is skipping failures.
        self._remove_agent_mcp()
        uv = shutil.which("uv")
        if uv is None:
            raise RuntimeError("uv is required to remove the OC-owned Omnigent tool")
        result = self.run([uv, "tool", "uninstall", "omnigent"], check=False, text=True)
        if result.returncode != 0 and not force:
            raise RuntimeError("uv could not uninstall Omnigent; retry with --force after inspection")
        return _archive_receipt(
            self.state_path,
            removal={
                "tool_uninstall_returncode": result.returncode,
                "auth_and_provider_data_preserved": True,
            },
        )

    def _set_activation(self, activation: str) -> None:
        if not self.state_path.is_file():
            return
        value = _read_json(self.state_path, schema=RECEIPT_SCHEMA)
        value["activation"] = activation
        value["updated_at"] = _now()
        _write_json(self.state_path, value)

    def _set_link_state(self, state: str, *, machine_ref: str,
                        provider_host_ref: str | None,
                        error_type: str | None = None) -> None:
        if not self.state_path.is_file():
            return
        value = _read_json(self.state_path, schema=RECEIPT_SCHEMA)
        value.update({
            "link_state": state,
            "machine_ref": machine_ref,
            "provider_host_ref": provider_host_ref,
            "link_updated_at": _now(),
            "updated_at": _now(),
        })
        if error_type:
            value["link_error_type"] = error_type
        else:
            value.pop("link_error_type", None)
        _write_json(self.state_path, value)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="oc runtime")
    parser.add_argument("--state", type=Path, required=True, help=argparse.SUPPRESS)
    parser.add_argument("--config", type=Path, required=True, help=argparse.SUPPRESS)
    parser.add_argument("--binary", help=argparse.SUPPRESS)
    parser.add_argument("--client-root", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--source", help="locked local source tree (repo fast-path)")
    parser.add_argument("--wheel", help="verified OC Omnigent runtime wheel")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("install").add_argument("--force", action="store_true")
    login = sub.add_parser("login")
    login.add_argument("--server", required=True)
    connect = sub.add_parser("connect")
    connect.add_argument("--server", required=True)
    connect.add_argument("--machine", dest="machine_ref")
    connect.add_argument("--non-interactive", action="store_true",
                         help="use existing Provider login; never prompt for authentication")
    connect.add_argument("--preserve-existing", action="store_true",
                         help=argparse.SUPPRESS)
    for name in ("pair", "start"):
        command = sub.add_parser(name)
        command.add_argument("--server")
        command.add_argument("--non-interactive", action="store_true")
        command.add_argument("--machine", dest="machine_ref")
    stop = sub.add_parser("stop")
    stop.add_argument("--server")
    stop.add_argument("--force", action="store_true")
    restart = sub.add_parser("restart")
    restart.add_argument("--server")
    restart.add_argument("--force", action="store_true")
    restart.add_argument("--non-interactive", action="store_true")
    status = sub.add_parser("status")
    status.add_argument("--server")
    status.add_argument("--json", action="store_true")
    status.add_argument(
        "--sessions", action="store_true",
        help="include sanitized Session ids/status (never title/workspace)",
    )
    logs = sub.add_parser("logs")
    logs.add_argument("--lines", "-n", type=int, default=50)
    logs.add_argument("--follow", "-f", action="store_true")
    logs.add_argument("--list", action="store_true")
    repair = sub.add_parser("repair")
    repair.add_argument("--server")
    leave = sub.add_parser("leave")
    leave.add_argument("--server")
    leave.add_argument("--force", action="store_true")
    for name in ("configure-agent-mcp", "remove-agent-mcp"):
        agent_mcp = sub.add_parser(name)
        agent_mcp.add_argument("--service-unit", default=AGENT_MCP_SERVICE_UNIT)
        if name == "remove-agent-mcp":
            agent_mcp.add_argument("--no-restart", action="store_true")
    launch = sub.add_parser("launch")
    launch.add_argument("--workspace")
    launch.add_argument("agent")
    launch.add_argument("agent_args", nargs=argparse.REMAINDER)
    runtime = sub.add_parser("agent-runtime")
    runtime.add_argument("arguments", nargs=argparse.REMAINDER)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    lifecycle = HostLifecycle(
        state_path=args.state.expanduser().resolve(),
        config_path=args.config.expanduser().resolve(),
        binary_override=args.binary,
        runtime_linker=lambda host_ref, machine_ref: link_runtime_host(
            host_ref, machine_ref, client_root=args.client_root,
        ),
        agent_mcp=lambda: resolve_agent_mcp(
            client_root=args.client_root,
            service_unit=getattr(args, "service_unit", AGENT_MCP_SERVICE_UNIT),
        ),
    )
    try:
        if args.command == "install":
            lifecycle.install(source=args.source, wheel=args.wheel, force=args.force)
        elif args.command == "login":
            lifecycle.login(args.server)
        elif args.command == "launch":
            lifecycle.launch_agent(args.agent, args.agent_args, workspace=args.workspace)
        elif args.command == "agent-runtime":
            lifecycle.agent_runtime(args.arguments)
        elif args.command == "connect":
            lifecycle.connect(args.server, source=args.source, wheel=args.wheel,
                              non_interactive=args.non_interactive,
                              machine_ref=args.machine_ref,
                              preserve_existing=args.preserve_existing)
        elif args.command in {"pair", "start"}:
            server = load_server(lifecycle.config_path, args.server)
            getattr(lifecycle, args.command)(
                server, non_interactive=args.non_interactive,
                machine_ref=args.machine_ref,
            )
        elif args.command == "stop":
            lifecycle.stop(load_server(lifecycle.config_path, args.server), force=args.force)
        elif args.command == "restart":
            lifecycle.restart(
                load_server(lifecycle.config_path, args.server),
                non_interactive=args.non_interactive,
                force=args.force,
            )
        elif args.command == "status":
            server = None
            try:
                server = load_server(lifecycle.config_path, args.server)
            except ValueError:
                if args.server:
                    raise
            lifecycle.status(server, json_output=args.json, sessions=args.sessions)
        elif args.command == "logs":
            if args.lines < 0:
                raise ValueError("--lines must be non-negative")
            lifecycle.logs(lines=args.lines, follow=args.follow, list_only=args.list)
        elif args.command == "repair":
            server = load_server(lifecycle.config_path, args.server) if args.server else None
            lifecycle.repair(source=args.source, wheel=args.wheel, server=server)
        elif args.command == "configure-agent-mcp":
            assert lifecycle.agent_mcp is not None
            print(agent_mcp_summary(lifecycle.agent_mcp().configure()))
        elif args.command == "remove-agent-mcp":
            assert lifecycle.agent_mcp is not None
            lifecycle.agent_mcp().remove(restart=not args.no_restart)
            print("OC MCP environment removed from the Omnigent Host user service.")
        elif args.command == "leave":
            server = None
            try:
                server = load_server(lifecycle.config_path, args.server)
            except ValueError:
                if args.server:
                    raise
            archived = lifecycle.leave(server, force=args.force)
            if archived:
                print(f"Omnigent Host receipt archived at {archived}")
        return 0
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"oc runtime: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "CONFIG_SCHEMA",
    "HostLifecycle",
    "MANAGED_AGENT_ENTRYPOINTS",
    "RECEIPT_SCHEMA",
    "UPSTREAM_COMMIT",
    "load_server",
    "host_ref_from_status",
    "link_runtime_host",
    "normalize_machine_ref",
    "normalize_server_url",
    "save_server",
]
