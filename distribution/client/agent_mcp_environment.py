"""Install the OC MCP endpoint and Hand credential into the Host's private env.

A Runner that executes an automatic Task has to reach OC back to write its
result.  The Agent bundle correctly stores only ``${OC_AGENT_MCP_URL}`` and
``${OC_AGENT_MCP_TOKEN}`` placeholders, so something on the machine must supply
them -- and until now nothing in the ``oc omnigent`` lifecycle did, which left
operators hand-editing a systemd unit or exporting a secret in a shell.

This module is that missing step.  It reads the endpoint and the dedicated,
revocable ``mcp`` Hand credential from the local ConnectionRegistry only, writes
them into a 0600 environment file plus a 0600 systemd drop-in for the *existing*
Host user service, and reloads that one service.  It never pairs, never
reinstalls, never touches Server/Machine/Workspace identity, and never emits a
token or any fragment of one -- receipts and errors carry presence booleans,
paths, variable names and refs, nothing else.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Sequence
from urllib.parse import urlsplit

from .state.layout import ClientLayout, atomic_private_write, credential_lock
from .connection import ConnectionRegistry, ClientConnectionError


RECEIPT_SCHEMA = "oc.agent-mcp-environment/1"
SERVICE_UNIT = "omnigent-host.service"
DROP_IN_NAME = "10-oc-agent-mcp.conf"
URL_VARIABLE = "OC_AGENT_MCP_URL"
TOKEN_VARIABLE = "OC_AGENT_MCP_TOKEN"
PASSTHROUGH_VARIABLE = "OMNIGENT_RUNNER_ENV_PASSTHROUGH"
#: Exactly the two names the Runner may inherit. Never a wildcard: a broader
#: value would hand every Session whatever else lives in the Host environment.
PASSTHROUGH_VALUE = f"{URL_VARIABLE},{TOKEN_VARIABLE}"

# Bearer tokens are token68; anything with whitespace or a control character
# could not survive an Authorization header and must not reach a unit file.
_FORBIDDEN_IN_VALUE = re.compile(r"[\s\x00-\x1f\x7f]")
_HOST = re.compile(r"^[A-Za-z0-9._-]+$")
#: What may appear in an unquoted ``EnvironmentFile`` value: enough for RFC 7235
#: token68 and for an absolute HTTP(S) URL, and nothing systemd or a shell would
#: reinterpret ($ ` " ' \ ; & | # whitespace).
_ENVIRONMENT_SAFE = re.compile(r"[A-Za-z0-9._~:/?%+=,@!*()\[\]-]+")
#: A drop-in path systemd can carry verbatim once ``%`` is doubled.
_PATH_SAFE = re.compile(r"[A-Za-z0-9._~:/%+=,@()\[\]-]+")

Run = Callable[..., subprocess.CompletedProcess[str]]


def read_process_environ(pid: int) -> bytes:
    """The running service's own environment block, as the kernel reports it.

    ``os.environ`` of this process would say nothing about the service, and
    ``systemctl show -p Environment`` would print values, so the readback goes
    through /proc and keeps only names.
    """
    try:
        return Path(f"/proc/{pid}/environ").read_bytes()
    except OSError:
        return b""


class AgentMcpEnvironmentError(RuntimeError):
    """A fixed, payload-free failure.

    ``str()`` of this is printed by the CLI, so it is built from a stable code
    and a static hint only -- never from a credential, URL or file body.
    """

    def __init__(self, code: str, hint: str = "") -> None:
        super().__init__(f"{code}{': ' + hint if hint else ''}")
        self.code = code


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _read_private(path: Path, *, code: str, single_line: bool = True) -> str:
    """Read one Client-owned private file without following a symlink.

    ``single_line`` is the rule for a value destined for a unit file; the
    credential index is a JSON document and is read with it off.

    The open and the checks share a descriptor, so a path swapped between them
    cannot smuggle in a different file.
    """
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except (FileNotFoundError, NotADirectoryError):
        raise AgentMcpEnvironmentError(code, "missing private Client state") from None
    except OSError:
        # ELOOP lands here: the path is a symlink, which is never acceptable.
        raise AgentMcpEnvironmentError(code, "unreadable or non-regular private Client state") from None
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode):
            raise AgentMcpEnvironmentError(code, "private Client state is not a regular file")
        if info.st_uid != os.geteuid():
            raise AgentMcpEnvironmentError(code, "private Client state is owned by another user")
        if info.st_mode & 0o077:
            raise AgentMcpEnvironmentError(code, "private Client state has unsafe permissions")
        with os.fdopen(descriptor, "rb") as stream:
            descriptor = -1
            raw = stream.read(64 * 1024)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise AgentMcpEnvironmentError(code, "private Client state is not UTF-8") from None
    # One terminating newline is how the registrar writes the file; anything
    # else stays in the value so a smuggled CR/LF is rejected below.
    if text.endswith("\n"):
        text = text[:-1]
    if not text:
        raise AgentMcpEnvironmentError(code, "private Client state is empty")
    if single_line and _FORBIDDEN_IN_VALUE.search(text):
        raise AgentMcpEnvironmentError(code, "private Client state contains illegal characters")
    return text


def _require_directory(path: Path, *, code: str) -> None:
    """Refuse a private parent directory that is a link or group/world visible."""
    try:
        info = os.lstat(path)
    except OSError:
        raise AgentMcpEnvironmentError(code, "missing private Client directory") from None
    if not stat.S_ISDIR(info.st_mode):
        raise AgentMcpEnvironmentError(code, "private Client directory is not a directory")
    if info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise AgentMcpEnvironmentError(code, "private Client directory is not exclusively owned")


def mcp_url(endpoint: str) -> str:
    """Derive the MCP URL from the registry endpoint, rejecting odd authorities."""
    parts = urlsplit(endpoint)
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        raise AgentMcpEnvironmentError("endpoint-invalid", "not an absolute HTTP(S) URL")
    if parts.username or parts.password or "@" in parts.netloc:
        raise AgentMcpEnvironmentError("endpoint-invalid", "embedded credentials are not allowed")
    if parts.query or parts.fragment:
        raise AgentMcpEnvironmentError("endpoint-invalid", "query or fragment is not allowed")
    host = parts.hostname or ""
    if not _HOST.fullmatch(host):
        raise AgentMcpEnvironmentError("endpoint-invalid", "host is not a plain name or address")
    try:
        port = parts.port
    except ValueError:
        raise AgentMcpEnvironmentError("endpoint-invalid", "port is out of range") from None
    if port is not None and not 1 <= port <= 65535:
        raise AgentMcpEnvironmentError("endpoint-invalid", "port is out of range")
    value = f"{parts.scheme}://{parts.netloc}{parts.path}".rstrip("/") + "/mcp"
    if _FORBIDDEN_IN_VALUE.search(value):
        raise AgentMcpEnvironmentError("endpoint-invalid", "URL contains illegal characters")
    return value


def _environment_body(url: str, token: str) -> bytes:
    """Render the three assignments for a systemd ``EnvironmentFile``.

    Quoting is deliberately not attempted.  An ``EnvironmentFile`` is parsed by
    systemd with shell-like rules that do **not** match an ``Environment=`` line
    in a unit: a double-quoted value still expands ``$VAR``, and a ``\\"``
    escape makes the unit fail to start outright (measured on systemd 249 under
    WSL).  Rather than reproduce those quirks, every value is restricted to a
    charset that needs no quoting -- which a token68 bearer credential and a
    validated HTTPS URL already satisfy -- and anything else is refused.
    """
    lines = [f"{name}={_plain(value, name)}" for name, value in (
        (URL_VARIABLE, url), (TOKEN_VARIABLE, token),
        (PASSTHROUGH_VARIABLE, PASSTHROUGH_VALUE),
    )]
    return ("\n".join(lines) + "\n").encode("utf-8")


def _plain(value: str, name: str) -> str:
    if not _ENVIRONMENT_SAFE.fullmatch(value):
        raise AgentMcpEnvironmentError(
            "value-unquotable",
            f"{name} contains a character that cannot be written unquoted")
    return value


def _drop_in_body(environment_file: Path) -> bytes:
    """Render the drop-in. Here ``%`` *is* a specifier, so it is doubled."""
    literal = str(environment_file)
    if not _PATH_SAFE.fullmatch(literal):
        raise AgentMcpEnvironmentError(
            "path-unquotable",
            "the private environment file path contains a character systemd "
            "would reinterpret; move OC_CLIENT_HOME somewhere plainer")
    path = literal.replace("%", "%%")
    return (
        "# Written by `oc omnigent configure-agent-mcp`. Do not edit by hand.\n"
        "[Service]\n"
        f'EnvironmentFile={path}\n'
    ).encode("utf-8")


@dataclass
class AgentMcpEnvironment:
    layout: ClientLayout
    service_unit: str = SERVICE_UNIT
    config_home: Path | None = None
    run: Run = subprocess.run
    environ_reader: Callable[[int], bytes] = read_process_environ

    @property
    def environment_file(self) -> Path:
        return self.layout.root / "components" / "omnigent-host" / "agent-mcp.env"

    @property
    def drop_in(self) -> Path:
        base = self.config_home or Path(
            os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
        )
        return Path(base) / "systemd" / "user" / f"{self.service_unit}.d" / DROP_IN_NAME

    @property
    def receipt_path(self) -> Path:
        return self.layout.root / "receipts" / "agent-mcp" / f"{self.service_unit}.json"

    # -- credential -------------------------------------------------------

    def _credential(self) -> tuple[str, str, str]:
        """Return (url, token, label) from private state only.

        ``allow_environment`` and ``allow_legacy`` are both off: an ambient
        ``OC_TOKEN`` or the historical catch-all ``access-token`` would hand the
        Runner a Founder-scoped credential that cannot be revoked on its own.
        """
        registry = ConnectionRegistry(self.layout)
        _require_directory(self.layout.root / "credentials", code="credential-missing")
        index = self._index()
        row = index.get("mcp")
        if not isinstance(row, dict) or row.get("kind") != "hand" or not row.get("label"):
            raise AgentMcpEnvironmentError(
                "credential-missing", "no indexed MCP Hand; run `oc mcp register` first")
        try:
            endpoint = registry.endpoint(allow_environment=False)
        except ClientConnectionError:
            raise AgentMcpEnvironmentError("endpoint-missing", "no private OC endpoint") from None
        token = _read_private(registry.credential_path("mcp"), code="credential-missing")
        label = str(row["label"])
        if _FORBIDDEN_IN_VALUE.search(label):
            raise AgentMcpEnvironmentError("credential-missing", "MCP Hand label is malformed")
        return mcp_url(endpoint), token, label

    def _index(self) -> dict:
        path = self.layout.root / "credentials" / "index.json"
        raw = _read_private(path, code="credential-missing", single_line=False)
        try:
            value = json.loads(raw)
        except ValueError:
            raise AgentMcpEnvironmentError("credential-missing", "Client index is not JSON") from None
        if (not isinstance(value, dict) or value.get("schema") != "oc.client-credentials/1"
                or not isinstance(value.get("credentials"), dict)):
            raise AgentMcpEnvironmentError("credential-missing", "Client index has an unknown shape")
        return value["credentials"]

    # -- service ----------------------------------------------------------

    def _systemctl(self, *arguments: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        try:
            return self.run(["systemctl", "--user", *arguments],
                            check=check, text=True, capture_output=True)
        except FileNotFoundError:
            raise AgentMcpEnvironmentError(
                "service-unavailable", "systemctl --user is not available") from None
        except subprocess.CalledProcessError as error:
            # Upstream output can echo unit contents, so only the verb survives.
            raise AgentMcpEnvironmentError(
                "service-command-failed", f"`systemctl --user {arguments[0]}` failed "
                f"(exit {error.returncode})") from None

    def _require_installed_service(self) -> None:
        """The drop-in only makes sense next to a real, unmasked unit we found."""
        unit = self.drop_in.parent.parent / self.service_unit
        try:
            info = os.lstat(unit)
        except OSError:
            raise AgentMcpEnvironmentError(
                "service-missing",
                "no Omnigent Host user service; run `oc omnigent connect` first") from None
        if not stat.S_ISREG(info.st_mode):
            raise AgentMcpEnvironmentError("service-missing", "Host service unit is not a regular file")
        state = self._systemctl("show", "-p", "LoadState", "--value",
                                self.service_unit, check=False).stdout.strip()
        if state == "masked":
            raise AgentMcpEnvironmentError("service-masked", "Host service is masked")

    def _observe(self) -> dict:
        """Read back what the running service actually has. Names only."""
        shown = self._systemctl(
            "show", "-p", "MainPID", "-p", "ActiveState", self.service_unit, check=False).stdout
        fields = dict(
            line.split("=", 1) for line in shown.splitlines() if "=" in line
        )
        pid = fields.get("MainPID", "0").strip()
        present = {URL_VARIABLE: False, TOKEN_VARIABLE: False, PASSTHROUGH_VARIABLE: False}
        passthrough_matches = False
        if pid.isdigit() and pid != "0":
            for item in self.environ_reader(int(pid)).split(b"\0"):
                name, _, value = item.partition(b"=")
                key = name.decode("utf-8", "replace")
                if key in present:
                    present[key] = True
                if key == PASSTHROUGH_VARIABLE:
                    passthrough_matches = value.decode("utf-8", "replace") == PASSTHROUGH_VALUE
        return {
            "active_state": fields.get("ActiveState", "unknown").strip(),
            "main_pid": int(pid) if pid.isdigit() else 0,
            "variables_present": present,
            "passthrough_exact": passthrough_matches,
        }

    def _reload_and_restart(self) -> dict:
        self._systemctl("daemon-reload")
        self._systemctl("restart", self.service_unit)
        return self._observe()

    # -- public -----------------------------------------------------------

    def configure(self) -> dict:
        """Install the private environment, idempotently.

        Re-running with an identical, already reconciled configuration is a
        no-op: restarting a healthy Host would drop live Sessions for nothing.
        """
        self._require_installed_service()
        with credential_lock(self.layout):
            url, token, label = self._credential()
            body, drop_in = _environment_body(url, token), _drop_in_body(self.environment_file)
            previous_receipt = self._receipt()
            unchanged = (self._current(self.environment_file) == body
                         and self._current(self.drop_in) == drop_in)
            if unchanged and previous_receipt.get("reconciled") is True:
                observed = self._observe()
                if (all(observed["variables_present"].values())
                        and observed["passthrough_exact"]
                        and observed["active_state"] == "active"):
                    return self._write_receipt(label=label, observed=observed,
                                               reconciled=True, restarted=False)
            restore = {path: self._current(path) for path in (self.environment_file, self.drop_in)}
            atomic_private_write(self.environment_file, body)
            atomic_private_write(self.drop_in, drop_in)
            try:
                observed = self._reload_and_restart()
            except AgentMcpEnvironmentError:
                self._restore(restore)
                raise
            reconciled = (all(observed["variables_present"].values())
                          and observed["passthrough_exact"])
            receipt = self._write_receipt(label=label, observed=observed,
                                          reconciled=reconciled, restarted=True)
            if not reconciled:
                raise AgentMcpEnvironmentError(
                    "not-reconciled",
                    "service restarted but the variables are not in its environment; "
                    f"receipt at {self.receipt_path} records needs-reconcile")
            return receipt

    def remove(self, *, restart: bool = True) -> dict:
        """Drop only OC's own files, leaving other drop-ins and the credential."""
        removed = []
        for path in (self.drop_in, self.environment_file):
            try:
                path.unlink()
                removed.append(str(path))
            except FileNotFoundError:
                continue
            except OSError:
                raise AgentMcpEnvironmentError(
                    "remove-failed", f"could not remove {path}") from None
        parent = self.drop_in.parent
        if parent.is_dir() and not any(parent.iterdir()):
            parent.rmdir()
        observed = None
        if removed and restart:
            observed = self._reload_and_restart()
        receipt = {"schema": RECEIPT_SCHEMA, "service_unit": self.service_unit,
                   "removed": removed, "removed_at": _now(),
                   "observed": observed, "reconciled": False, "configured": False}
        if self.receipt_path.exists() or removed:
            atomic_private_write(self.receipt_path, _json(receipt))
        return receipt

    # -- state ------------------------------------------------------------

    @staticmethod
    def _current(path: Path) -> bytes | None:
        try:
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        except OSError:
            return None
        with os.fdopen(descriptor, "rb") as stream:
            return stream.read(64 * 1024)

    def _restore(self, bodies: dict[Path, bytes | None]) -> None:
        """Put the previous files back, then try to leave the service consistent."""
        for path, body in bodies.items():
            if body is None:
                path.unlink(missing_ok=True)
            else:
                atomic_private_write(path, body)
        try:
            self._systemctl("daemon-reload")
            self._systemctl("restart", self.service_unit)
        except AgentMcpEnvironmentError:
            # The files are back but the process may still hold the attempted
            # environment. Say so rather than implying a clean rollback.
            atomic_private_write(self.receipt_path, _json({
                "schema": RECEIPT_SCHEMA, "service_unit": self.service_unit,
                "configured": False, "reconciled": False,
                "needs_reconcile": True, "observed_at": _now(),
            }))

    def _receipt(self) -> dict:
        raw = self._current(self.receipt_path)
        if raw is None:
            return {}
        try:
            value = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return {}
        return value if isinstance(value, dict) and value.get("schema") == RECEIPT_SCHEMA else {}

    def _write_receipt(self, *, label: str, observed: dict,
                       reconciled: bool, restarted: bool) -> dict:
        """Record presence and identity only -- never the token or a digest of it."""
        receipt = {
            "schema": RECEIPT_SCHEMA,
            "service_unit": self.service_unit,
            "configured": True,
            "reconciled": reconciled,
            "needs_reconcile": not reconciled,
            "restarted": restarted,
            "credential_label": label,
            "environment_file": str(self.environment_file),
            "drop_in": str(self.drop_in),
            "variables": [URL_VARIABLE, TOKEN_VARIABLE, PASSTHROUGH_VARIABLE],
            "passthrough": PASSTHROUGH_VALUE,
            "modes": {str(path): _mode(path) for path in (self.environment_file, self.drop_in)},
            "observed": observed,
            "observed_at": _now(),
        }
        atomic_private_write(self.receipt_path, _json(receipt))
        return receipt


def _mode(path: Path) -> str | None:
    try:
        return oct(os.lstat(path).st_mode & 0o777)
    except OSError:
        return None


def _json(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def resolve(*, client_root: str | Path | None = None,
            service_unit: str = SERVICE_UNIT,
            run: Run = subprocess.run,
            config_home: Path | None = None) -> AgentMcpEnvironment:
    return AgentMcpEnvironment(layout=ClientLayout.resolve(client_root),
                               service_unit=service_unit, run=run,
                               config_home=config_home)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="oc omnigent configure-agent-mcp")
    parser.add_argument("--client-root")
    parser.add_argument("--service-unit", default=SERVICE_UNIT)
    parser.add_argument("--remove", action="store_true",
                        help="remove only OC's own environment file and drop-in")
    parser.add_argument("--no-restart", action="store_true",
                        help="with --remove: leave the running service untouched")
    arguments = parser.parse_args(argv)
    environment = resolve(client_root=arguments.client_root, service_unit=arguments.service_unit)
    try:
        if arguments.remove:
            environment.remove(restart=not arguments.no_restart)
            print("OC MCP environment removed from the Host user service.")
        else:
            print(summary(environment.configure()))
    except AgentMcpEnvironmentError as error:
        print(f"oc agent MCP environment: {error}", file=sys.stderr)
        return 1
    except (ClientConnectionError, OSError):
        print("oc agent MCP environment: private Client state could not be read", file=sys.stderr)
        return 1
    return 0


def summary(receipt: dict) -> str:
    """One operator-facing block. Presence and modes only, never a value."""
    observed = receipt.get("observed") or {}
    present = observed.get("variables_present") or {}
    lines = [
        f"OC MCP environment installed for {receipt['service_unit']}.",
        f"  variables present : {', '.join(name for name, ok in present.items() if ok) or 'none'}",
        f"  passthrough exact : {observed.get('passthrough_exact')}",
        f"  env file / drop-in: {receipt['modes']}",
        f"  service           : {observed.get('active_state')} (pid {observed.get('main_pid')})",
        f"  restarted         : {receipt.get('restarted')}",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "AgentMcpEnvironment",
    "AgentMcpEnvironmentError",
    "PASSTHROUGH_VALUE",
    "PASSTHROUGH_VARIABLE",
    "RECEIPT_SCHEMA",
    "SERVICE_UNIT",
    "TOKEN_VARIABLE",
    "URL_VARIABLE",
    "mcp_url",
    "resolve",
    "summary",
]
