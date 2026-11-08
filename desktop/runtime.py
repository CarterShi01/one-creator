"""One-request product facade; credentials remain in the existing OC Client store.

The public entry is ``dispatch(request, effects=None)``. External effects are
isolated behind ``Effects`` so simulations never install services or use a
developer's credentials. Importing this module does not import POSIX deployment
code, launch a process, or read private state.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import io
import ipaddress
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlsplit

if __name__ == "__main__":
    if not getattr(sys, "frozen", False):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    # The packaged entry and the WSL/Client adapters must share exception and
    # effect classes rather than importing a second copy as desktop.runtime.
    sys.modules["desktop.runtime"] = sys.modules[__name__]

MAX_REQUEST = 64 * 1024
MAX_RESPONSE = 256 * 1024
SCHEMA = "oc.desktop-state/1"
ACTIONS = frozenset({
    "status", "doctor", "create", "join", "start", "stop", "disconnect",
    "connect-agent", "enable-execution", "disable-execution", "prepare-uninstall", "account-service",
    "connect-view", "disconnect-view", "owner-continue",
})
PHASES = frozenset({
    "unconfigured", "ready", "offline", "stopped", "authorization-required", "error",
})
FIELDS = {
    "status": set(), "doctor": set(), "start": set(), "stop": set(), "account-service": set(),
    "connect-view": {"confirmed", "endpoint"}, "disconnect-view": {"confirmed"}, "owner-continue": {"confirmed"},
    "disable-execution": set(), "disconnect": {"confirm", "confirmed"},
    "prepare-uninstall": {"confirmed"},
    "enable-execution": {"confirm", "confirmed", "providerUrl", "machineRef"},
    "join": {"confirm", "confirmed", "endpoint", "authorizationCode", "code"},
    "connect-agent": {"agent", "confirm", "confirmed", "code"},
    "create": {"confirm", "confirmed", "releaseUrl", "releaseArchive", "releaseDir",
               "configPath", "configFile", "cosignPath", "modelProvider", "officialHome"},
}


class FacadeError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def fail(code: str, message: str) -> None:
    raise FacadeError(code, message)


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            fail("invalid_request", "Duplicate JSON fields are not allowed.")
        result[key] = value
    return result


def _json(raw: bytes) -> Any:
    try:
        return json.loads(raw, object_pairs_hook=_pairs,
                          parse_constant=lambda _: fail("invalid_request", "Invalid JSON number."))
    except (ValueError, UnicodeError, RecursionError):
        fail("invalid_request", "A valid UTF-8 JSON object is required.")


def endpoint_origin(value: Any) -> str:
    if not isinstance(value, str) or not value or len(value) > 2048:
        fail("invalid_endpoint", "Use an HTTPS origin or a loopback HTTP origin.")
    if any(ord(c) <= 32 or ord(c) == 127 for c in value) or "\\" in value:
        fail("invalid_endpoint", "Endpoint contains unsupported characters.")
    try:
        parsed = urlsplit(value)
        host, port = parsed.hostname, parsed.port
    except ValueError:
        fail("invalid_endpoint", "Endpoint origin is invalid.")
    if (not host or parsed.scheme not in {"https", "http"}
            or parsed.username is not None or parsed.password is not None
            or parsed.path not in {"", "/"} or "?" in value or "#" in value
            or port == 0):
        fail("invalid_endpoint", "Endpoint must be an origin without credentials, path, query or fragment.")
    loopback = host.lower() == "localhost"
    try:
        address = ipaddress.ip_address(host)
        loopback = address.is_loopback and (address.version == 4 or address == ipaddress.ip_address("::1"))
    except ValueError:
        if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?", host):
            fail("invalid_endpoint", "Endpoint hostname is invalid.")
    if parsed.scheme == "http" and not loopback:
        fail("invalid_endpoint", "Remote OC connections require HTTPS.")
    host = host.lower()
    authority = f"[{host}]" if ":" in host else host
    default_port = 443 if parsed.scheme == "https" else 80
    if port is not None and port != default_port:
        authority += f":{port}"
    return f"{parsed.scheme}://{authority}"


def absolute_path(value: Any, label: str) -> Path:
    if not isinstance(value, str) or not value or "\x00" in value:
        fail("invalid_path", f"{label} must be an absolute non-root path.")
    path = Path(value)
    if not path.is_absolute() or path == Path(path.anchor):
        fail("invalid_path", f"{label} must be an absolute non-root path.")
    # Do not silently relocate caller-owned metadata through a link/junction.
    for part in (path, *path.parents):
        if part.is_symlink() or (hasattr(part, "is_junction") and part.is_junction()):
            fail("unsafe_state", f"{label} cannot traverse a symbolic link or junction.")
    return path


def default_state_root() -> Path:
    return Path.home() / ".oc" / "product"


def _private_read(path: Path, limit: int = MAX_REQUEST) -> bytes:
    try:
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or info.st_size > limit
                or (os.name != "nt" and (info.st_uid != os.geteuid() or info.st_mode & 0o077))):
            fail("unsafe_state", "Private state ownership, permissions or size is invalid.")
        with path.open("rb") as stream:
            body = stream.read(limit + 1)
        if len(body) > limit:
            fail("unsafe_state", "Private state exceeds its size limit.")
        return body
    except FileNotFoundError:
        raise
    except OSError:
        fail("state_unavailable", "Private state cannot be read.")


def _private_write(path: Path, body: bytes) -> None:
    absolute_path(str(path), "Private state")
    missing, parent = [], path.parent
    while not parent.exists():
        missing.append(parent)
        parent = parent.parent
    for directory in reversed(missing):
        directory.mkdir(mode=0o700)
    if os.name != "nt":
        info = path.parent.stat()
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            fail("unsafe_state", "Private state directory must be owner-only.")
    if path.exists():
        _private_read(path)
    temporary = path.with_name(f".{path.name}.{secrets.token_hex(8)}")
    try:
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(body)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _write_json(path: Path, document: Any) -> None:
    _private_write(path, (json.dumps(document, sort_keys=True) + "\n").encode())


@contextlib.contextmanager
def _state_lock(root: Path):
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name != "nt":
        info = root.stat()
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            fail("unsafe_state", "State root must be an owner-only directory.")
    path = root / ".runtime.lock"
    if path.is_symlink():
        fail("unsafe_state", "State lock cannot be a symbolic link.")
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(descriptor, "r+b") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or (os.name != "nt" and (info.st_uid != os.geteuid() or info.st_mode & 0o077))):
            fail("unsafe_state", "State lock ownership or file type is invalid.")
        locked = False
        try:
            if os.name == "nt":
                import msvcrt
                if path.stat().st_size == 0:
                    stream.write(b"\0")
                    stream.flush()
                stream.seek(0)
                try:
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError:
                    fail("busy", "Another product operation is active.")
            else:
                import fcntl
                try:
                    fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    fail("busy", "Another product operation is active.")
            locked = True
            yield
        finally:
            if locked:
                if os.name == "nt":
                    stream.seek(0)
                    msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(stream, fcntl.LOCK_UN)


def bounded_run(command, cwd=None, *, timeout=60, env=None, input_bytes=None) -> subprocess.CompletedProcess[str]:
    """Drain only bounded stdout, discard stderr, and never inherit stdin."""
    process = subprocess.Popen(
        list(command), cwd=cwd, stdin=subprocess.PIPE if input_bytes is not None else subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, env=env,
    )
    chunks: list[bytes] = []
    oversized = threading.Event()

    def drain():
        total = 0
        assert process.stdout is not None
        with process.stdout:
            while block := process.stdout.read(4096):
                total += len(block)
                if total > MAX_RESPONSE:
                    oversized.set()
                    process.kill()
                    return
                chunks.append(block)

    reader = threading.Thread(target=drain, daemon=True)
    reader.start()
    def send():
        if process.stdin is not None:
            try:
                with process.stdin:
                    process.stdin.write(input_bytes)
            except (OSError, BrokenPipeError):
                pass
    writer = threading.Thread(target=send, daemon=True)
    if input_bytes is not None:
        writer.start()
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
        fail("command_timeout", "The owned operation timed out; inspect its existing lifecycle status.")
    finally:
        reader.join(timeout=5)
        if input_bytes is not None:
            writer.join(timeout=5)
    if reader.is_alive() or oversized.is_set():
        fail("command_output_limit", "The owned operation exceeded its output limit.")
    return subprocess.CompletedProcess(command, process.returncode,
                                       b"".join(chunks).decode("utf-8", errors="replace"), "")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Effects:
    """Thin adapters to public Deployment/Distribution contracts."""

    def __init__(self, *, client_root: Path | None = None, run=bounded_run, http=None):
        self.client_root = client_root or Path.home() / ".oc" / "client"
        self.run = run
        self.http = http or self._http

    @staticmethod
    def _http(endpoint, path, *, method="GET", body=None, token=None):
        endpoint = endpoint_origin(endpoint)
        headers = {"Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if token is not None:
            headers["Authorization"] = "Bearer " + token
        request = urllib.request.Request(
            endpoint + path, method=method, headers=headers,
            data=json.dumps(body).encode() if body is not None else None,
        )
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
            with opener.open(request, timeout=4) as response:
                deadline, content = time.monotonic() + 8, bytearray()
                while True:
                    if time.monotonic() > deadline:
                        fail("endpoint_unreachable", "OC response exceeded its time limit.")
                    block = response.read1(min(4096, MAX_REQUEST + 1 - len(content)))
                    if not block:
                        break
                    content.extend(block)
                    if len(content) > MAX_REQUEST:
                        fail("invalid_response", "OC response exceeded its size limit.")
                return response.status, _json(bytes(content))
        except urllib.error.HTTPError as error:
            not_forwarded = error.headers.get("x-oc-gateway") == "not-forwarded" if error.headers else False
            error.close()
            return error.code, {"gatewayNotForwarded": not_forwarded}
        except (OSError, urllib.error.URLError, ValueError):
            fail("endpoint_unreachable", "OC could not be reached securely; no local brain was created.")

    def probe(self, endpoint):
        try:
            code, value = self.http(endpoint, "/health/live")
            return code == 200 and isinstance(value, dict) and value.get("ok") is True and value.get("service") == "oc-app"
        except FacadeError:
            return False

    def _registry(self):
        from distribution.client.connection import ConnectionRegistry
        return ConnectionRegistry.resolve(self.client_root)

    def _wsl_rpc(self, action, **inputs):
        executable = shutil.which("wsl.exe")
        if not executable:
            fail("prerequisite_missing", "The existing Windows OC Client requires WSL with Python 3.")
        if not hasattr(self, "_bridge_path_cache"):
            roots = [Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1])),
                     Path(__file__).resolve().parents[1]]
            candidates = [root / "distribution" / "cli" / "oc-product.pyz" for root in roots]
            candidates.extend(root / "distribution" / ".gen" / "oc-product.pyz" for root in roots)
            source = next((p for p in candidates if p.is_file()), None)
            if source is None:
                fail("prerequisite_missing", "The packaged OC WSL bridge is missing; rebuild the owned product bridge resource.")
            facade = next((root / "distribution" / "cli" / "oc.ps1" for root in roots
                           if (root / "distribution" / "cli" / "oc.ps1").is_file()), None)
            shell = shutil.which("powershell.exe")
            if facade is None or shell is None:
                fail("prerequisite_missing", "The owned Windows OC facade is unavailable.")
            self._bridge_path_cache = (shell, facade, source)
        shell, facade, source = self._bridge_path_cache
        timeout = 900 if action.startswith("deployment-") else 600
        payload = json.dumps({"action": action, "input": inputs}).encode()
        if len(payload) > MAX_REQUEST:
            fail("request_too_large", "Structured WSL input exceeded its size limit; no secret was placed in process arguments.")
        response = self.run([shell, "-NoLogo", "-NoProfile", "-NonInteractive", "-File", str(facade),
                             "product-rpc", str(source)], timeout=timeout,
                            input_bytes=payload)
        document = _json(response.stdout.encode())
        if not isinstance(document, dict) or type(document.get("ok")) is not bool:
            fail("invalid_response", "The existing WSL Client returned an invalid structured response.")
        if document["ok"] is not True:
            error = document.get("error")
            if not isinstance(error, dict) or not re.fullmatch(r"[a-z_]{1,80}", str(error.get("code", ""))):
                fail("client_operation_failed", "The existing WSL Client operation failed safely.")
            raise FacadeError(error["code"], str(error.get("message", "The WSL Client operation failed."))[:400])
        if response.returncode or not isinstance(document.get("result"), dict):
            fail("invalid_response", "The existing WSL Client did not confirm operation completion.")
        return document["result"]

    def check_connection(self, endpoint):
        if sys.platform == "win32":
            self._wsl_rpc("check", endpoint=endpoint)
            return
        for path in (self.client_root / "app-base-url",):
            if path.exists():
                raw = _private_read(path)
                existing = _json(raw).get("server_url") if path.suffix == ".json" else raw.decode().strip()
                if endpoint_origin(existing) != endpoint:
                    fail("brain_conflict", "This user already has a different OC connection; disconnect it explicitly first.")
        pending = self.client_root / "pending-link.json"
        if pending.exists():
            saved = _json(_private_read(pending))
            if saved.get("endpoint") != endpoint:
                fail("brain_conflict", "A device authorization is already pending; it cannot switch OC.")

    def authorized(self, endpoint):
        if sys.platform == "win32":
            return self._wsl_rpc("authorized", endpoint=endpoint)["authorized"] is True
        from distribution.client.connection import ClientConnectionError
        try:
            registry = self._registry()
            if endpoint_origin(registry.endpoint(allow_environment=False)) != endpoint:
                return False
            token = registry.token("client-device", allow_legacy=False, allow_environment=False)
        except (ClientConnectionError, OSError):
            return False
        code, result = self.http(endpoint, "/v1/account/hands", token=token)
        return code == 200 and isinstance(result, dict) and result.get("ok") is True and isinstance(result.get("hands"), list)

    @staticmethod
    def _authorization(saved):
        uri = saved.get("verification_uri")
        code = saved.get("user_code")
        if not isinstance(uri, str) or not isinstance(code, str) or not re.fullmatch(r"[A-Z2-9]{4}-[A-Z2-9]{4}", code):
            fail("enrollment_incomplete", "Device authorization is incomplete; cancel it explicitly before starting again.")
        parsed = urlsplit(uri)
        origin = endpoint_origin(f"{parsed.scheme}://{parsed.netloc}")
        if parsed.query or parsed.fragment or not parsed.path.startswith("/") or "\\" in uri or any(ord(c) < 32 for c in uri):
            fail("invalid_response", "OC returned an unsafe verification URL.")
        return {"verificationUrl": origin + parsed.path + "?request=" + code,
                "userCode": code, "expiresAt": saved["expires_at"]}

    def enroll(self, endpoint, code=None):
        if sys.platform == "win32":
            return self._wsl_rpc("enroll", endpoint=endpoint, code=code).get("authorization")
        self.check_connection(endpoint)
        if self.authorized(endpoint):
            return None

        from distribution.client.state.layout import ClientLayout, credential_lock
        layout = ClientLayout(self.client_root)
        layout.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if os.name != "nt" and (layout.root.stat().st_uid != os.geteuid() or layout.root.stat().st_mode & 0o077):
            fail("unsafe_state", "The existing Client root must be owner-private.")
        with credential_lock(layout):
            pending = self.client_root / "pending-link.json"
            if pending.exists():
                saved = _json(_private_read(pending))
                if saved.get("endpoint") != endpoint:
                    fail("brain_conflict", "A different OC authorization is pending.")
            else:
                if code is not None:
                    fail("authorization_not_pending", "Start device authorization before supplying its one-time code.")
                if (self.client_root / "credentials" / "client-device").exists():
                    fail("authorization_required", "An existing unverified device credential was preserved; resolve or revoke it through the existing Client before re-enrolling.")
                machine_path = self.client_root / "machine-ref"
                machine = (_private_read(machine_path).decode().strip() if machine_path.exists()
                           else "machine://desktop-" + secrets.token_hex(12))
                if not re.fullmatch(r"machine://[a-z0-9][a-z0-9._-]{0,127}", machine):
                    fail("unsafe_state", "The existing machine identity is invalid.")
                verifier = secrets.token_urlsafe(48)
                saved = {
                    "schema": "oc.pending-link/1", "endpoint": endpoint, "agent": "mcp",
                    "machine_ref": machine, "machine_label": "OC desktop",
                    "project_hint": None, "runtime_url": None, "code_verifier": verifier,
                    "expires_at": int(time.time()) + 600,
                }
                _private_write(machine_path, (machine + "\n").encode())
                _write_json(pending, saved)
                challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
                status, result = self.http(endpoint, "/v1/account/device-authorizations", method="POST",
                                           body={"agent": "mcp", "machine_ref": machine,
                                                 "machine_label": "OC desktop", "code_challenge": challenge})
                if status != 201 or not isinstance(result, dict) or result.get("ok") is not True:
                    fail("authorization_failed", "OC did not start device authorization; its private recovery journal was retained.")
                ttl = result.get("expires_in")
                if type(ttl) is not int or not 1 <= ttl <= 3600:
                    fail("invalid_response", "OC returned an invalid authorization lifetime.")
                saved.update(user_code=result.get("user_code"), verification_uri=result.get("verification_uri"),
                             expires_at=int(time.time()) + ttl)
                self._authorization(saved)
                _write_json(pending, saved)
            if not saved.get("exchange_complete") and saved.get("expires_at", 0) <= time.time():
                fail("authorization_expired", "Device authorization expired; disconnect the pending link before starting again.")
            if code is None and not saved.get("exchange_complete"):
                return self._authorization(saved)
            if not saved.get("exchange_complete"):
                if saved.get("exchange_started"):
                    fail("enrollment_incomplete", "The previous code exchange has an unknown outcome; do not re-enroll automatically.")
                saved["exchange_started"] = True
                _write_json(pending, saved)
                status, result = self.http(endpoint, "/v1/account/device-authorizations/exchange", method="POST",
                                           body={"authorization_code": code, "code_verifier": saved["code_verifier"]})
                if status == 400:
                    saved.pop("exchange_started", None)
                    _write_json(pending, saved)
                    fail("authorization_invalid", "The one-time authorization code is invalid, used or expired.")
                if status != 200 or not isinstance(result, dict) or result.get("ok") is not True:
                    fail("authorization_failed", "Device exchange failed; private recovery state was retained.")
                if not all(isinstance(result.get(k), str) and result[k].strip()
                           for k in ("principal_ref", "client_credential", "credential_label")):
                    fail("invalid_response", "OC returned an incomplete device enrollment.")
                if (result.get("machine_ref") != saved["machine_ref"] or result.get("agent") != "mcp"
                        or any(ord(c) < 33 or ord(c) == 127 for c in result["client_credential"])
                        or len(result["client_credential"]) > 4096
                        or not re.fullmatch(r"principal://[a-z][a-z0-9-]{0,127}", result["principal_ref"])
                        or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,127}", result["credential_label"])):
                    fail("invalid_response", "OC device enrollment did not match this machine or returned invalid credential metadata.")
                saved.update(exchange_complete=True, **{k: result[k] for k in
                             ("principal_ref", "client_credential", "credential_label")})
                _write_json(pending, saved)
            credential = self.client_root / "credentials" / "client-device"
            index_path = self.client_root / "credentials" / "index.json"
            index = (_json(_private_read(index_path)) if index_path.exists()
                     else {"schema": "oc.client-credentials/1", "credentials": {}})
            if index.get("schema") != "oc.client-credentials/1" or not isinstance(index.get("credentials"), dict):
                fail("unsafe_state", "Existing Client credential index is invalid.")
            existing = index["credentials"].get("client-device")
            row = {"kind": "client", "label": saved["credential_label"]}
            if existing is not None and existing != row:
                fail("brain_conflict", "Existing device credentials must not be overwritten.")
            if credential.exists() and _private_read(credential).decode().strip() != saved["client_credential"]:
                fail("brain_conflict", "An existing unverified device credential was preserved.")
            _private_write(credential, (saved["client_credential"] + "\n").encode())
            index["credentials"]["client-device"] = row
            _write_json(index_path, index)
            _private_write(self.client_root / "app-base-url", (endpoint + "\n").encode())
            _private_write(self.client_root / "principal-ref", (saved["principal_ref"] + "\n").encode())
            targets = self.client_root / "targets.json"
            if not targets.exists():
                _write_json(targets, [])
            pending.unlink()
        return None

    def pending_authorization(self, endpoint):
        if sys.platform == "win32":
            return self._wsl_rpc("pending", endpoint=endpoint).get("authorization")
        pending = self.client_root / "pending-link.json"
        if not pending.exists():
            return None
        saved = _json(_private_read(pending))
        if saved.get("endpoint") != endpoint or saved.get("exchange_complete"):
            return None
        return self._authorization(saved)

    def owner_continuation(self, root, endpoint):
        if sys.platform == "win32":
            return self._wsl_deployment("deployment-owner", root, endpoint=endpoint).get("authorization")
        from deployment.first_boot import first_boot_plan
        try:
            plan = first_boot_plan(root)
        except (OSError, ValueError, RuntimeError):
            return None
        url = plan.get("claim_url")
        if not isinstance(url, str):
            return None
        parsed = urlsplit(url)
        origin = endpoint_origin(f"{parsed.scheme}://{parsed.netloc}")
        if parsed.path not in {"/account", "/console"} or parsed.query or not re.fullmatch(r"claim=[2-9A-HJ-NP-Z]{4}-[2-9A-HJ-NP-Z]{4}", parsed.fragment):
            fail("invalid_response", "Owner continuation URL did not match the existing safe claim contract.")
        return {"verificationUrl": origin + parsed.path + "#" + parsed.fragment,
                "expiresAt": plan.get("expires_at")}

    def begin_owner(self, root):
        if sys.platform == "win32":
            return self._wsl_deployment("deployment-owner-start", root).get("ready")
        from deployment.first_boot import complete_first_boot, first_boot_plan
        from deployment.pairing import claim_status, pair_instance
        from deployment.status import instance_status
        from deployment.docker_environment import local_docker_environment
        try:
            if first_boot_plan(root).get("state") == "ready_for_login":
                return True
        except (OSError, ValueError, RuntimeError):
            pass
        config = _json(_private_read(root / "config" / "instance.json", 1024 * 1024))
        official = config.get("environment", {}).get("OC_OFFICIAL_HOME_ORIGIN")
        if not official:
            return None
        docker_name = shutil.which("docker")
        if not docker_name:
            fail("docker_unavailable", "Docker must be available to complete the existing first-owner setup.")
        runner = lambda c, cwd: self.run(c, cwd, timeout=600, env=local_docker_environment())
        status = instance_status(root, runner=runner, probe=self._declared_probe)
        if not status.get("ready"):
            fail("owner_authorization_required", "Start the installed local brain before continuing its first-owner authorization.")
        try:
            pair_instance(root, endpoint_origin(official), status, instance_name="OC",
                          cockpit_url="http://127.0.0.1:8787/cockpit")
            claimed = claim_status(root)
            if claimed.get("state") != "claimed":
                return False
            complete_first_boot(root, "http://127.0.0.1:8787", status, docker=Path(docker_name),
                                timeout_seconds=1, open_browser=lambda url: False,
                                owner_runner=runner, apply=True)
            return True
        except (OSError, ValueError, RuntimeError):
            if self.owner_continuation(root, "http://127.0.0.1:8787"):
                return False
            fail("owner_authorization_required", "The existing first-owner authority could not be reached or completed; retry Connect when it is available.")

    def connect_agent(self, endpoint, agent):
        if sys.platform == "win32":
            result = self._wsl_rpc("register", endpoint=endpoint, agent=agent)
            declaration = result.get("registration", {})
            transport = declaration.get("transport", {})
            command, arguments = transport.get("command"), transport.get("args")
            if not isinstance(command, str) or not isinstance(arguments, list) or not all(isinstance(a, str) for a in arguments):
                fail("invalid_response", "The WSL MCP bridge declaration is invalid.")
            result["registration"] = {**declaration, "transport": {
                "type": "stdio", "command": "wsl.exe", "args": ["--exec", command, *arguments],
            }}
            from distribution.client.host_registration import register as register_host
            result.update(register_host(agent, result["registration"], client_root=self.client_root, home=Path.home()))
            return result
        from distribution.client import mcp_registration
        from distribution.client.state.layout import ClientLayout
        command = str(Path.home() / ".local" / "bin" / "oc")
        if not Path(command).is_file():
            command = str(self.ensure_mcp_launcher())
            arguments = ["--hand", "mcp"]
        else:
            arguments = None
        with self._client_transport(mcp_registration, endpoint):
            declaration = mcp_registration.register(layout=ClientLayout(self.client_root), command=command,
                                                      arguments=arguments)
        from distribution.client.host_registration import register as register_host
        native = register_host(agent, declaration, client_root=self.client_root, home=Path.home())
        return {"agent": agent, "hand": "mcp", "registration": declaration,
                "registrationState": "host-action-required", "sessionsOwned": False,
                **self.execution_metadata(endpoint), **native}

    def ensure_mcp_launcher(self):
        """Install only the missing MCP entry via the existing owned-file transaction."""
        import shlex
        from distribution.apply import package_applier
        root = self.client_root / "bin"
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        state = self.client_root / "installations" / "product-mcp-launcher" / "user.json"
        package = self.client_root / "bootstrap" / "product-mcp-launcher"
        command = [sys.executable]
        if not getattr(sys, "frozen", False):
            command.append(str(Path(__file__).resolve()))
        command.append("--mcp-proxy")
        script = ("#!/bin/sh\nexec " + " ".join(shlex.quote(value) for value in command) + ' "$@"\n').encode()
        records = [{"path": "oc-mcp", "digest": "sha256:" + hashlib.sha256(script).hexdigest(),
                    "mode": 0o700}]
        manifest = {"target": "product-mcp-launcher", "profiles": [], "mcp_servers": [],
                    "files": records, "release_digest": "sha256:" + hashlib.sha256(
                        json.dumps(records, sort_keys=True).encode()).hexdigest()}
        _private_write(package / "payload" / "oc-mcp", script)
        _write_json(package / "package.json", manifest)
        previous = package_applier.HERE
        package_applier.HERE = package
        try:
            outcome = package_applier.prepare(root, state)
            if outcome != "noop":
                package_applier.commit(root, state)
        finally:
            package_applier.HERE = previous
        return root / "oc-mcp"

    @contextlib.contextmanager
    def _client_transport(self, module, endpoint):
        """Bound the existing Client's injectable urllib module reference.

        Only that module's reference is scoped; stdlib/global openers and other
        clients are untouched. Its public journaling, locking and revocation
        rules execute unchanged.
        """
        original = module.urllib
        deadline, remaining = time.monotonic() + 30, 16

        def open_request(request, timeout=None):
            nonlocal remaining
            remaining -= 1
            if remaining < 0 or time.monotonic() > deadline:
                fail("client_request_limit", "Client lifecycle exceeded its request/time budget; recovery state was retained.")
            parsed = urlsplit(request.full_url)
            if (endpoint_origin(f"{parsed.scheme}://{parsed.netloc}") != endpoint
                    or parsed.query or parsed.fragment):
                fail("invalid_endpoint", "Client lifecycle attempted to change its confirmed OC endpoint.")
            authorization = request.get_header("Authorization", "")
            token = authorization.removeprefix("Bearer ") if authorization else None
            code, value = self.http(endpoint, parsed.path, method=request.get_method(),
                                    body=_json(request.data) if request.data else None, token=token)
            if code >= 300:
                headers = {"x-oc-gateway": "not-forwarded"} if isinstance(value, dict) and value.get("gatewayNotForwarded") else {}
                raise urllib.error.HTTPError(request.full_url, code, "", headers, None)
            if request.get_method() == "DELETE" and (not isinstance(value, dict) or value.get("ok") is not True):
                fail("revocation_unverified", "OC did not confirm credential revocation; private authority and connection were retained.")
            payload = json.dumps(value).encode()
            if len(payload) > MAX_REQUEST:
                fail("invalid_response", "Client lifecycle response exceeded its size limit.")
            return io.BytesIO(payload)

        request_proxy = SimpleNamespace(
            Request=urllib.request.Request, urlopen=open_request,
            build_opener=lambda *handlers: SimpleNamespace(open=open_request),
        )
        module.urllib = SimpleNamespace(request=request_proxy, error=urllib.error,
                                       parse=urllib.parse)
        try:
            yield
        finally:
            module.urllib = original

    def execution_metadata(self, endpoint):
        if sys.platform == "win32":
            return self._wsl_rpc("metadata", endpoint=endpoint)
        else:
            path = self.client_root / "machine-ref"
            machine = _private_read(path).decode().strip() if path.exists() else None
            config = self.client_root / "components" / "omnigent-host" / "config.json"
            provider = _json(_private_read(config)).get("server_url") if config.exists() else None
        if machine is not None and (not isinstance(machine, str) or not re.fullmatch(r"machine://[a-z0-9][a-z0-9._-]{0,127}", machine)):
            fail("unsafe_state", "The admitted machine identity is invalid.")
        return {"machineRef": machine, "providerUrl": endpoint_origin(provider) if provider is not None else None}

    def _oc(self, arguments, *, timeout=60):
        if sys.platform != "win32" and arguments[:1] == ["omnigent"]:
            from distribution.client.product_rpc import ProductEffects
            return ProductEffects(bridge_root=Path(__file__).resolve().parents[1],
                                  client_root=self.client_root, run=self.run, http=self.http)._oc(arguments, timeout=timeout)
        if sys.platform == "win32":
            candidates = [
                Path.home() / ".oc" / "bin" / "oc.ps1",
                Path(__file__).resolve().parents[1] / "distribution" / "cli" / "oc.ps1",
                Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1])) / "distribution" / "cli" / "oc.ps1",
                self.client_root / "lib" / "distribution" / "cli" / "oc.ps1",
            ]
            launcher = next((p for p in candidates if p.is_file()), None)
            shell = shutil.which("powershell.exe")
            if launcher is None or not shell:
                fail("prerequisite_missing", "The existing OC Windows/WSL facade is not installed.")
            command = [shell, "-NoLogo", "-NoProfile", "-NonInteractive",
                       "-File", str(launcher), *arguments]
        else:
            candidates = [
                Path.home() / ".local" / "bin" / "oc",
                Path(__file__).resolve().parents[1] / "distribution" / "cli" / "oc",
                Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1])) / "distribution" / "cli" / "oc",
                self.client_root / "lib" / "distribution" / "cli" / "oc",
            ]
            launcher = next((p for p in candidates if p.is_file()), None)
            if launcher is None:
                fail("prerequisite_missing", "The existing OC Client launcher is not installed.")
            command = ["/bin/bash", str(launcher), *arguments]
        environment = {k: v for k, v in os.environ.items()
                       if not k.startswith("OC_") and k not in {"PYTHONPATH", "PYTHONHOME"}}
        result = self.run(command, timeout=timeout, env=environment)
        if result.returncode:
            fail("client_operation_failed", "The existing OC Client operation failed; credentials and command output were withheld.")
        return result.stdout

    def execution_status(self, endpoint):
        if sys.platform == "win32":
            return self._wsl_rpc("execution-status", providerUrl=endpoint)
        state = self.client_root / "installations" / "omnigent-host" / "user.json"
        binary = shutil.which("omnigent") or shutil.which("omni")
        receipt = None
        if state.exists():
            receipt = _json(_private_read(state))
            candidate = receipt.get("binary")
            if not binary and isinstance(candidate, str) and Path(candidate).is_absolute() and Path(candidate).is_file():
                binary = candidate
        if not binary:
            return {"status": "disabled", "hostOnline": False, "machineLinked": False}
        try:
            completed = self.run([binary, "host", "status", "--all", "--json"], timeout=25)
            if completed.returncode:
                return {"status": "unknown", "hostOnline": False, "machineLinked": False}
            value = _json(completed.stdout.encode())
        except FacadeError as error:
            if error.code == "prerequisite_missing":
                return {"status": "disabled", "hostOnline": False, "machineLinked": False}
            return {"status": "unknown", "hostOnline": False, "machineLinked": False}
        except (OSError, subprocess.SubprocessError):
            return {"status": "unknown", "hostOnline": False, "machineLinked": False}
        rows = value.get("daemons") if isinstance(value, dict) else None
        if not isinstance(rows, list) or len(rows) > 200:
            fail("invalid_response", "The existing Host returned an invalid status.")
        if any(not isinstance(r, dict) or r.get("process") not in {"online", "offline"} for r in rows):
            return {"status": "unknown", "hostOnline": False, "machineLinked": False}
        live = [r for r in rows if isinstance(r, dict) and r.get("process") == "online"]
        if endpoint is not None and any(r.get("server_url") != endpoint for r in live):
            fail("brain_conflict", "A Host for another OC is active; it will not be switched or stopped.")
        online = bool(live) and all(r.get("host_status") == "online" and not r.get("error") for r in live)
        linked, machine_ref = False, None
        if receipt is not None:
            linked = receipt.get("link_state") == "linked"
            machine_ref = receipt.get("machine_ref")
        return {"status": "online" if online else "offline", "hostOnline": online,
                "machineLinked": linked, "hostId": live[0].get("host_id") if len(live) == 1 else None,
                "machineRef": machine_ref}

    def prepare_execution(self, endpoint, provider_url, machine_ref, receipt):
        if sys.platform == "win32":
            self._wsl_rpc("prepare-execution", endpoint=endpoint, providerUrl=provider_url, machineRef=machine_ref, receipt=receipt)
            return
        admitted = self.execution_metadata(endpoint)["machineRef"]
        if machine_ref != admitted:
            fail("machine_conflict", "Execution must use this enrolled machine's identity.")
        observed = self.execution_status(provider_url)
        if observed["status"] == "unknown":
            fail("execution_state_unknown", "Existing Host state cannot be verified; no Host was started or stopped.")
        if observed["hostOnline"] and (receipt is None or observed.get("hostId") != receipt.get("hostId")):
            fail("execution_not_owned", "An existing Host was preserved; desktop cannot claim or stop its sessions.")

    def owned_execution_receipt(self, endpoint):
        if sys.platform == "win32":
            return self._wsl_rpc("execution-receipt", endpoint=endpoint).get("receipt")
        path = self.client_root / "installations" / "product-execution" / "receipt.json"
        if not path.exists():
            return None
        value = _json(_private_read(path))
        if (not isinstance(value, dict) or set(value) != {"schema", "endpoint", "providerUrl", "machineRef", "hostId"}
                or value.get("schema") != "oc.product-execution/1" or value.get("endpoint") != endpoint
                or endpoint_origin(value.get("providerUrl")) != value["providerUrl"]
                or not isinstance(value.get("machineRef"), str)
                or not re.fullmatch(r"machine://[a-z0-9][a-z0-9._-]{0,127}", value["machineRef"])
                or not isinstance(value.get("hostId"), str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,255}", value["hostId"])):
            fail("unsafe_state", "Product execution activation receipt is invalid.")
        observed = self.execution_status(value["providerUrl"])
        if observed["status"] == "unknown" or (observed["hostOnline"] and observed.get("hostId") != value["hostId"]):
            fail("execution_ownership_unknown", "Recorded Host identity could not be verified; no Host was stopped.")
        return {key: value[key] for key in ("providerUrl", "machineRef", "hostId")}

    def set_execution(self, endpoint, enabled, *, provider_url=None, machine_ref=None, receipt=None):
        if sys.platform == "win32":
            return self._wsl_rpc("set-execution", endpoint=endpoint, enabled=enabled,
                                 providerUrl=provider_url, machineRef=machine_ref, receipt=receipt)["receipt"]
        if provider_url is None:
            fail("provider_metadata_missing", "No execution provider URL was supplied or advertised by the existing Host configuration.")
        if enabled:
            previous = self.execution_status(provider_url)
            machine = _private_read(self.client_root / "machine-ref").decode().strip()
            if not re.fullmatch(r"machine://[a-z0-9][a-z0-9._-]{0,127}", machine):
                fail("unsafe_state", "Existing machine identity is invalid.")
            if machine_ref is not None and machine_ref != machine:
                fail("machine_conflict", "Execution must use this enrolled machine's identity.")
            if previous["hostOnline"]:
                if receipt is None or receipt.get("hostId") != previous.get("hostId"):
                    fail("execution_not_owned", "An existing Host was preserved; desktop cannot claim or stop its sessions.")
                return receipt
            self._oc(["omnigent", "connect", "--server", provider_url, "--non-interactive", "--machine", machine], timeout=180)
            observed = self.execution_status(provider_url)
            if not observed["hostOnline"] or not observed["machineLinked"]:
                fail("execution_not_ready", "Host activation was requested, but online state and OC Machine linking are not both verified.")
            if not isinstance(observed.get("hostId"), str) or not observed["hostId"]:
                fail("execution_ownership_unknown", "The new Host identity was not verified; desktop will not stop an unowned Host.")
            return {"providerUrl": provider_url, "machineRef": machine, "hostId": observed["hostId"]}
        else:
            if not isinstance(receipt, dict) or not receipt.get("hostId"):
                fail("execution_not_owned", "No verified desktop Host ownership receipt exists; no Host was stopped.")
            observed = self.execution_status(provider_url)
            if not observed["hostOnline"]:
                if observed["status"] == "unknown":
                    fail("execution_ownership_unknown", "Host state is unknown; ownership and connection were preserved.")
                return receipt
            proof = self.owned_execution_receipt(endpoint)
            if (observed.get("hostId") != receipt["hostId"]
                    or (observed.get("machineRef") != receipt["machineRef"] and proof != receipt)):
                fail("execution_not_owned", "The live Host no longer matches the desktop ownership receipt; no Host was stopped.")
            self._oc(["omnigent", "stop", "--server", provider_url], timeout=90)
            if self.execution_status(provider_url)["hostOnline"]:
                fail("execution_still_active", "The Host is still online; the connection was preserved.")
            return receipt

    def disconnect(self, endpoint):
        if sys.platform == "win32":
            self._wsl_rpc("disconnect", endpoint=endpoint)
            from distribution.client.host_registration import remove_all
            remove_all(client_root=self.client_root, home=Path.home())
            return
        self.check_connection(endpoint)
        from distribution.client import credential_lifecycle
        from distribution.client.state.layout import ClientLayout
        index = self.client_root / "credentials" / "index.json"
        pending = self.client_root / "pending-link.json"
        if pending.exists():
            saved = _json(_private_read(pending))
            if saved.get("exchange_started") or saved.get("exchange_complete"):
                fail("enrollment_incomplete", "Resolve the private exchange recovery journal before disconnecting.")
        if index.exists():
            with self._client_transport(credential_lifecycle, endpoint):
                credential_lifecycle.revoke_all(layout=ClientLayout(self.client_root))
        credentials = self.client_root / "credentials"
        remaining = list(credentials.rglob("*")) if credentials.exists() else []
        if len(remaining) > 256 or any(
            (path.is_file() or path.is_symlink()) and path.name not in {"index.json", ".lock"}
            for path in remaining
        ):
            fail("credential_recovery_required", "Unindexed Client credentials or recovery files remain; resolve them through the existing Client before disconnecting.")
        pending.unlink(missing_ok=True)
        for name in ("app-base-url", "principal-ref", "mcp-registration.json"):
            path = self.client_root / name
            if path.exists():
                _private_read(path)
                path.unlink()
        from distribution.client.host_registration import remove_all
        remove_all(client_root=self.client_root, home=Path.home())

    def doctor(self, root, inputs):
        if sys.platform == "win32":
            values = getattr(self, "_installer_values", None) or self._release_inputs({})
            if not values.get("installerImage") or not values.get("installerVersion"):
                return {"host_ready": False, "install_ready": False, "read_only": True,
                        "failures": ["installer-release-metadata"],
                        "checks": [{"id": "installer-release-metadata", "status": "fail",
                                    "summary": "Approved signed-installer image/version metadata is unavailable.",
                                    "remediation": "Supply the approved Personal release resources; the existing WSL/Docker installer route will then run its real Linux doctor."}]}
            return self._wsl_deployment("deployment-doctor", root)
        self._docker_path()
        from deployment.doctor import run_doctor
        from deployment.model import build_plan
        report = run_doctor(build_plan("local", root), runner=lambda c: self.run(c, timeout=15))
        # Doctor observations can contain raw executable output. The product
        # surface exposes only the owner's static check descriptions/results.
        return {
            **{k: report[k] for k in ("read_only", "host_ready", "install_ready", "failures", "warnings") if k in report},
            "checks": [{k: row[k] for k in ("id", "status", "summary", "remediation") if k in row}
                       for row in report.get("checks", [])],
        }

    @staticmethod
    def _release_inputs(inputs):
        values = dict(inputs)
        sources = {"releaseUrl", "releaseArchive", "releaseDir"}
        supplied = any(k in values for k in sources)
        candidates = [Path(__file__).parent / "resources" / "personal-release.json"]
        if getattr(sys, "frozen", False):
            candidates.insert(0, Path(sys.executable).parent / "personal-release.json")
            candidates.insert(1, Path(sys.executable).parent / "resources" / "personal-release.json")
        for path in candidates:
            if path.is_file():
                if path.stat().st_size > MAX_REQUEST:
                    fail("release_invalid", "Packaged release metadata is too large.")
                metadata = _json(path.read_bytes())
                if not isinstance(metadata, dict):
                    fail("release_invalid", "Packaged release metadata is invalid.")
                values.update({k: v for k, v in metadata.items()
                               if k in sources | {"configPath", "cosignPath", "cosignSha256", "installerImage", "installerVersion", "officialHome"}
                               and k not in values and (not supplied or k not in sources)})
                break
        return values

    def account_service(self, instance_root):
        origin = self._release_inputs({}).get("officialHome")
        config_path = instance_root / "config" / "instance.json" if instance_root else None
        if config_path and config_path.exists():
            config = _json(_private_read(config_path, 1024 * 1024))
            if not isinstance(config, dict) or not isinstance(config.get("environment"), dict):
                fail("configuration_invalid", "The installed public account configuration is invalid.")
            origin = config["environment"].get("OC_OFFICIAL_HOME_ORIGIN") or origin
        if not origin:
            return {"available": False, "reason": "This developer build has no approved official account origin. Configure a signed Personal release or use the existing browser account flow."}
        normalized = endpoint_origin(origin)
        if not normalized.startswith("https://"):
            fail("official_home_invalid", "The official account service must be a public HTTPS origin.")
        return {"available": True, "officialOrigin": normalized}

    @staticmethod
    def _cosign(values):
        if values.get("cosignPath"):
            return values["cosignPath"]
        if getattr(sys, "frozen", False):
            tool = Path(sys.executable).parent / "tools" / ("cosign.exe" if sys.platform == "win32" else "cosign")
            if tool.exists():
                expected = values.get("cosignSha256", "")
                if not isinstance(expected, str) or not re.fullmatch(r"[a-fA-F0-9]{64}", expected):
                    fail("signature_verifier_unapproved", "The bundled verifier has no approved SHA256 in Personal release metadata.")
                absolute_path(str(tool), "Bundled verifier")
                if not tool.is_file() or tool.stat().st_size > 128 * 1024 * 1024:
                    fail("signature_verifier_invalid", "The bundled verifier file is invalid.")
                with tool.open("rb") as stream:
                    actual = hashlib.file_digest(stream, "sha256").hexdigest()
                if actual != expected.lower():
                    fail("signature_verifier_invalid", "The bundled verifier did not match its approved SHA256.")
                return str(tool)
        return shutil.which("cosign")

    @staticmethod
    def _docker_path():
        located = shutil.which("docker")
        if located or sys.platform != "darwin":
            return located
        # Finder-launched applications do not inherit an interactive shell's
        # PATH. Discover only Docker Desktop's existing native CLI locations.
        candidates = (
            Path("/Applications/Docker.app/Contents/Resources/bin/docker"),
            Path.home() / ".docker" / "bin" / "docker",
            Path("/usr/local/bin/docker"),
        )
        for candidate in candidates:
            if candidate.is_file() and os.access(candidate, os.X_OK):
                os.environ["PATH"] = str(candidate.parent) + os.pathsep + os.environ.get("PATH", "")
                return str(candidate)
        return None

    @staticmethod
    def _model_input(values):
        if "modelProvider" not in values:
            return None
        if "configPath" in values:
            fail("configuration_conflict", "Choose modelProvider or an existing configFile/configPath, not both.")
        supplied = values["modelProvider"]
        fields = {"provider", "endpoint", "api_key", "model", "dimension"}
        if (not isinstance(supplied, dict) or set(supplied) != fields
                or supplied.get("provider") != "openai-compatible"
                or any(not isinstance(supplied.get(k), str) or not supplied[k].strip()
                       for k in ("endpoint", "api_key", "model"))):
            fail("model_provider_invalid", "Supply the supported indexing provider, endpoint, API key, embedding model and explicit dimension.")
        from deployment.onboarding import OnboardingError, model_provider_from_values, _official_origin
        try:
            model = model_provider_from_values(**{k: supplied[k] for k in fields - {"provider"}})
        except OnboardingError:
            fail("model_provider_invalid", "The indexing provider values do not satisfy the existing deployment configuration contract.")
        official = values.get("officialHome")
        if not isinstance(official, str) or not official:
            fail("official_home_required", "Supply the public officialHome origin in create input or approved Personal release metadata.")
        try:
            official = _official_origin(official)
        except OnboardingError:
            fail("official_home_invalid", "officialHome must be a credential-free public HTTPS origin.")
        return model, official

    def _wizard_config(self, path, model, official):
        from deployment.config import CONFIG_SCHEMA, write_private_config
        from deployment.onboarding import (
            OnboardingError, build_personal_user_environment, discover_handoff_public_key,
        )
        absolute_path(str(path), "Canonical private configuration")
        if path.exists():
            saved = _json(_private_read(path, 1024 * 1024))
            if (not isinstance(saved, dict) or set(saved) != {"schema", "environment"}
                    or saved.get("schema") != CONFIG_SCHEMA or not isinstance(saved.get("environment"), dict)):
                fail("configuration_invalid", "The existing canonical private configuration was preserved.")
            # Never rotate or overwrite an already owned canonical input here.
            key = saved["environment"].get("OC_HOME_HANDOFF_VERIFY_PUBLIC_KEY_B64")
        else:
            def open_public_key(request, *, timeout):
                parsed = urlsplit(request.full_url)
                origin = endpoint_origin(f"{parsed.scheme}://{parsed.netloc}")
                status, document = self.http(origin, parsed.path)
                stream = io.BytesIO(json.dumps(document).encode())
                return SimpleNamespace(status=status, read=stream.read, close=stream.close,
                                       geturl=lambda: request.full_url)
            try:
                key = discover_handoff_public_key(official, opener=open_public_key)
            except (OnboardingError, FacadeError):
                fail("official_home_unavailable", "The existing official Home verification key could not be securely discovered.")
        try:
            environment = build_personal_user_environment(
                target="local", official_home=official, private_public_origin=None,
                model_provider=model, handoff_public_key_base64=key,
            )
        except OnboardingError:
            fail("configuration_invalid", "The canonical indexing/identity configuration failed the existing onboarding contract.")
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if os.name != "nt":
            info = path.parent.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
                fail("unsafe_state", "Canonical private configuration directories must remain owner-only.")
        write_private_config(path, environment, apply=True)
        return str(path)

    @staticmethod
    def _create_rpc_input(values):
        result = {"values": {k: values[k] for k in ("releaseUrl", "releaseArchive", "releaseDir") if k in values}}
        if "modelProvider" in values:
            result.update(modelProvider=values["modelProvider"], officialHome=values["officialHome"])
        else:
            result["config"] = _json(_private_read(Path(values["configPath"]), MAX_REQUEST // 2))
        return result

    def prepare_create(self, root, inputs):
        values = self._release_inputs(inputs)
        model_input = self._model_input(values)
        if sys.platform == "win32" and (not values.get("installerImage") or not values.get("installerVersion")):
            fail("installer_metadata_required", "Approved digest-pinned Personal installer image/version metadata is required for the existing WSL/container installation route.")
        sources = [k for k in ("releaseUrl", "releaseArchive", "releaseDir") if k in values]
        if len(sources) != 1:
            fail("release_required", "Supply exactly one signed Personal release URL, absolute archive or absolute release directory.")
        for name in ("releaseArchive", "releaseDir", "configPath", "cosignPath"):
            if name in values:
                absolute_path(values[name], name)
        if model_input is None:
            if "configPath" not in values:
                fail("configuration_required", "Complete the indexing provider wizard or supply an existing owner-private deployment configuration.")
            if not Path(values["configPath"]).is_file():
                fail("configuration_required", "The deployment configuration file is unavailable.")
            _private_read(Path(values["configPath"]), 1024 * 1024)
        else:
            model, official = model_input
            values["modelProvider"] = {"provider": "openai-compatible", **model}
            values["officialHome"] = official
        if sys.platform == "win32":
            self._installer_values = values
            self._wsl_deployment("deployment-prepare", root, **self._create_rpc_input(values))
            return values
        if not self._docker_path():
            fail("docker_unavailable", "Docker is not installed or is not in PATH.")
        cosign = self._cosign(values)
        if not cosign or not Path(cosign).is_absolute() or not Path(cosign).is_file():
            fail("signature_verifier_missing", "The trusted cosign verifier is unavailable.")
        values["cosignPath"] = cosign
        report = self.doctor(root, values)
        if not report.get("host_ready"):
            ids = report.get("failures", [])
            known = {"operating-system", "architecture", "cpu", "memory", "disk",
                     "instance-root", "docker-cli", "docker-engine", "docker-compose",
                     "compose-project-name", "port-8787", "instance-parent"}
            blockers = ", ".join(item for item in ids if item in known) or "host prerequisites"
            fail("prerequisite_missing", "Local deployment is blocked by: " + blockers + ". Run doctor before retrying.")
        return values

    def install(self, root, instance_id, values, staging):
        if sys.platform == "win32":
            self._installer_values = values
            self._wsl_deployment("deployment-install", root, instanceId=instance_id,
                                 **self._create_rpc_input(values))
            return
        from deployment.acquire import acquire_release_archive, acquire_release_url
        from deployment.config import load_config
        from deployment.doctor import run_doctor
        from deployment.executor import execute_install
        from deployment.model import build_plan
        from deployment.release import load_release
        from deployment.signature import verify_release_signature
        runner = lambda c: self.run(c, timeout=40, env={"PATH": os.environ.get("PATH", "")})
        cosign = Path(values["cosignPath"])
        if "releaseDir" in values:
            release = load_release(Path(values["releaseDir"]))
            signature = verify_release_signature(release, cosign=cosign, runner=runner)
        else:
            staging.mkdir(mode=0o700, parents=True, exist_ok=True)
            destination = staging / ("release-" + secrets.token_hex(8))
            if "releaseUrl" in values:
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect()).open
                release, signature = acquire_release_url(
                    values["releaseUrl"], destination, cosign=cosign,
                    signature_runner=runner, opener=opener, apply=True,
                )
            else:
                release, signature = acquire_release_archive(
                    Path(values["releaseArchive"]), destination, cosign=cosign,
                    signature_runner=runner, apply=True,
                )
        if signature.get("verified") is not True:
            fail("signature_invalid", "The selected Personal release did not pass the existing signature trust gate.")
        plan = build_plan("local", root)
        doctor = run_doctor(plan, release_available=True, runner=lambda c: self.run(c, timeout=15))
        docker = Path(self._docker_path() or "")
        from deployment.docker_environment import local_docker_environment
        generated = None
        try:
            model_input = self._model_input(values)
            if model_input is not None:
                if not doctor.get("host_ready"):
                    fail("prerequisite_missing", "The existing deployment doctor blocked local installation; no private wizard configuration was written.")
                staging.mkdir(mode=0o700, parents=True, exist_ok=True)
                generated = staging / ("configuration-" + secrets.token_hex(8)) / "instance.json"
                config = Path(self._wizard_config(generated, *model_input))
            else:
                config = Path(values["configPath"])
            load_config(config, release)
            execute_install(
                plan, doctor, release, signature, private_config=config,
                instance_id=instance_id,
                installed_at=datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
                docker=docker, apply=True,
                runner=lambda c, cwd: self.run(c, cwd, timeout=600, env=local_docker_environment()),
                probe=lambda item: self._declared_probe(item),
            )
        finally:
            if generated is not None:
                generated.unlink(missing_ok=True)
                if generated.parent.exists():
                    generated.parent.rmdir()
        try:
            self.begin_owner(root)
        except FacadeError:
            # Installation remains installed, but not owner-authorized.
            pass

    def _wsl_deployment(self, action, root, **inputs):
        values = getattr(self, "_installer_values", None) or self._release_inputs({})
        return self._wsl_rpc(action, key=str(root), installerImage=values.get("installerImage"),
                             installerVersion=values.get("installerVersion"), **inputs)

    def _declared_probe(self, item):
        parsed = urlsplit(item["url"])
        endpoint_origin(f"{parsed.scheme}://{parsed.netloc}")
        if parsed.query or parsed.fragment:
            return False
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
            request = urllib.request.Request(item["url"], method="GET")
            with opener.open(request, timeout=4) as response:
                # Signed release probes attest HTTP status, not a JSON body.
                # In particular the existing edge /healthz is plain text.
                return response.status in item["statuses"]
        except urllib.error.HTTPError as error:
            code = error.code
            error.close()
            return not 300 <= code < 400 and code in item["statuses"]
        except (OSError, urllib.error.URLError, FacadeError):
            return False

    def local_status(self, root):
        if sys.platform == "win32":
            return self._wsl_deployment("deployment-status", root)
        from deployment.status import instance_status
        from deployment.docker_environment import local_docker_environment
        value = instance_status(root, runner=lambda c, cwd: self.run(c, cwd, timeout=35, env=local_docker_environment()),
                                probe=self._declared_probe)
        value["live"] = bool(value.get("live")) or any(
            item.get("state") in {"running", "restarting", "paused"}
            for item in value.get("containers", [])
        )
        value["ownerReady"] = False
        if value.get("installed") and value.get("ready"):
            from deployment.first_boot import first_boot_plan
            try:
                value["ownerReady"] = first_boot_plan(root).get("state") == "ready_for_login"
            except (OSError, ValueError, RuntimeError):
                pass
        return {key: bool(value.get(key)) for key in ("installed", "live", "ready", "ownerReady")}

    def local_control(self, root, start):
        if sys.platform == "win32":
            self._wsl_deployment("deployment-control", root, start=start)
            return
        from deployment.start_stop import control_instance
        from deployment.docker_environment import local_docker_environment
        control_instance(root, start=start, apply=True,
                         runner=lambda c, cwd: self.run(c, cwd, timeout=90, env=local_docker_environment()),
                         probe=self._declared_probe)


def _empty_state():
    return {"schema": SCHEMA, "mode": None, "endpoint": None, "phase": "unconfigured",
            "instanceRoot": None, "instanceId": None, "stopped": False,
            "agents": [], "executionEnabled": False, "executionReceipt": None, "lastError": None,
            "installerImage": None, "installerVersion": None, "viewerOnly": False}


def _load_state(root):
    path = root / "state.json"
    if not path.exists() and not path.is_symlink():
        return _empty_state()
    saved = _json(_private_read(path))
    empty = _empty_state()
    if isinstance(saved, dict) and "viewerOnly" not in saved:
        saved = {**saved, "viewerOnly": False}
    if isinstance(saved, dict) and set(saved) == set(empty) - {"installerImage", "installerVersion"}:
        saved = {**saved, "installerImage": None, "installerVersion": None}
    if (not isinstance(saved, dict) or set(saved) != set(empty) or saved.get("schema") != SCHEMA
            or saved.get("mode") not in {None, "create", "join"} or saved.get("phase") not in PHASES
            or type(saved.get("stopped")) is not bool or type(saved.get("executionEnabled")) is not bool
            or type(saved.get("viewerOnly")) is not bool
            or (saved.get("lastError") is not None and (not isinstance(saved["lastError"], str)
                                                       or not re.fullmatch(r"[a-z_]{1,80}", saved["lastError"])))
            or not isinstance(saved.get("agents"), list)
            or any(a not in {"mcp", "claude", "claude-code", "codex"} for a in saved["agents"])):
        fail("unsafe_state", "Desktop metadata is invalid; it was not reset or replaced.")
    if saved["mode"] is None:
        if saved != empty:
            fail("unsafe_state", "Unconfigured desktop metadata contains a connection.")
    else:
        if saved["viewerOnly"] and (saved["mode"] != "join" or saved["agents"]
                                   or saved["executionEnabled"] or saved["executionReceipt"] is not None):
            fail("unsafe_state", "Viewer metadata cannot own Agent or Host execution.")
        if endpoint_origin(saved["endpoint"]) != saved["endpoint"]:
            fail("unsafe_state", "Saved endpoint origin is invalid.")
        if saved["mode"] == "create":
            expected = root / "instance"
            if (absolute_path(saved["instanceRoot"], "Instance root") != expected
                    or not isinstance(saved["instanceId"], str)
                    or not re.fullmatch(r"[a-f0-9]{32}", saved["instanceId"])):
                fail("unsafe_state", "The local instance does not belong to this state root.")
        elif saved["instanceRoot"] is not None or saved["instanceId"] is not None:
            fail("unsafe_state", "A joined machine cannot own a local brain.")
        if saved["installerImage"] is not None or saved["installerVersion"] is not None:
            if (saved["mode"] != "create" or not isinstance(saved["installerImage"], str)
                    or not re.fullmatch(r"ghcr\.io/cartershi01/contextoctopus-personal-installer@sha256:[0-9a-f]{64}", saved["installerImage"])
                    or not isinstance(saved["installerVersion"], str)
                    or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?", saved["installerVersion"])):
                fail("unsafe_state", "The saved signed-installer metadata is invalid.")
        receipt = saved["executionReceipt"]
        if receipt is not None:
            if (not isinstance(receipt, dict) or set(receipt) != {"providerUrl", "machineRef", "hostId"}
                    or not isinstance(receipt["machineRef"], str)
                    or not re.fullmatch(r"machine://[a-z0-9][a-z0-9._-]{0,127}", receipt["machineRef"])
                    or not isinstance(receipt["hostId"], str) or not receipt["hostId"]
                    or endpoint_origin(receipt["providerUrl"]) != receipt["providerUrl"]):
                fail("unsafe_state", "Desktop Host ownership metadata is invalid.")
    return saved


def _snapshot(state, effects):
    result = {"mode": state["mode"], "endpoint": state["endpoint"], "phase": state["phase"],
              "agents": list(state["agents"]),
              "execution": {"enabled": state["executionEnabled"], "status": "disabled",
                            "hostOnline": False, "machineLinked": False, "owned": False},
              "local": {"installed": False, "live": False, "ready": False}}
    if state["lastError"] is not None:
        result["lastError"] = state["lastError"]
    if state["mode"] is None:
        return result
    endpoint = state["endpoint"]
    if state["viewerOnly"]:
        result.update(viewerOnly=True, authorizationScope="browser-session",
                      phase="ready" if effects.probe(endpoint) else "offline")
        result["nextStep"] = "Open Workspace; its browser session decides access. Agent enrollment is separate."
        return result
    if state["mode"] == "join" or state["agents"] or state["executionEnabled"] or state["executionReceipt"]:
        metadata = effects.execution_metadata(endpoint)
        result.update(metadata)
        provider = (state.get("executionReceipt") or {}).get("providerUrl", metadata["providerUrl"])
        observed = effects.execution_status(provider)
        result["execution"].update({k: observed[k] for k in ("status", "hostOnline", "machineLinked")})
        result["execution"]["owned"] = state.get("executionReceipt") is not None
    if state["mode"] == "create":
        local = effects.local_status(Path(state["instanceRoot"]))
        result["local"] = {k: bool(local.get(k)) for k in ("installed", "live", "ready")}
        if not local.get("installed"):
            result["phase"] = "error"
        elif state["stopped"] and not local.get("live"):
            result["phase"] = "stopped"
        elif not local.get("ready"):
            result["phase"] = "offline"
        else:
            result["phase"] = "ready" if local.get("ownerReady") else "authorization-required"
            if not local.get("ownerReady"):
                result["nextStep"] = "Complete the existing deployment first-owner/finish-setup authorization flow."
                continuation = effects.owner_continuation(Path(state["instanceRoot"]), endpoint)
                if continuation:
                    result["authorization"] = continuation
    elif not effects.probe(endpoint):
        result["phase"] = "offline"
    else:
        try:
            result["phase"] = "ready" if effects.authorized(endpoint) else "authorization-required"
        except FacadeError as error:
            if error.code != "endpoint_unreachable":
                raise
            result["phase"] = "offline"
    if state["mode"] == "join" or (state["mode"] == "create" and local.get("ownerReady") and state["agents"]):
        pending = effects.pending_authorization(endpoint)
        if pending:
            result["authorization"] = pending
            result["phase"] = "authorization-required"
    if state["lastError"] is not None and result["phase"] == "ready":
        result["phase"] = "error"
    return result


def _prepare_uninstall(state, root, effects):
    previous_mode = state["mode"]
    if state["viewerOnly"]:
        state = _empty_state()
        _write_json(root / "state.json", state)
        return {"prepared": True, "safeToUninstall": True, "dataPreserved": True,
                "previousMode": previous_mode, "authority": "browser-only",
                "state": _snapshot(state, effects)}
    if previous_mode is not None:
        endpoint, receipt = state["endpoint"], state["executionReceipt"]
        if state["executionEnabled"] or receipt is not None:
            effects.set_execution(endpoint, False, provider_url=(receipt or {}).get("providerUrl"),
                                  receipt=receipt)
            observed = effects.execution_status((receipt or {}).get("providerUrl"))
            if observed.get("status") not in {"disabled", "offline"} or observed.get("hostOnline") is not False:
                fail("execution_ownership_unknown", "The owned Host has no verified stopped state; uninstall was blocked.")
            # Commit each verified boundary before remote revocation or Core
            # control: a later failure must retain an accurate recovery state.
            state["executionEnabled"] = False
            _write_json(root / "state.json", state)
        if previous_mode == "create":
            instance_root = Path(state["instanceRoot"])
            if effects.local_status(instance_root).get("installed") is not True:
                fail("installation_incomplete", "The local installation cannot be verified; preserve it and use existing deployment recovery before uninstalling.")
            effects.local_control(instance_root, False)
            local = effects.local_status(instance_root)
            if local.get("installed") is not True or local.get("live") is not False:
                fail("local_brain_running", "The owned local brain has no verified stopped state; uninstall was blocked.")
            state.update(stopped=True, phase="stopped", lastError=None)
            _write_json(root / "state.json", state)
        else:
            # Revocation must not remove a connection used by an unowned Host,
            # nor treat an unavailable provider as proof that no Host exists.
            provider = (receipt or {}).get("providerUrl")
            if provider is None:
                provider = effects.execution_metadata(endpoint)["providerUrl"]
            execution = effects.execution_status(provider)
            if execution.get("status") not in {"disabled", "offline", "online"}:
                fail("execution_state_unknown", "Host state cannot be verified; uninstall was blocked and the connection was retained.")
            if execution.get("hostOnline") is not False:
                fail("execution_not_owned", "An active Host was preserved; uninstall cannot revoke its connection.")
            if not effects.probe(endpoint):
                fail("endpoint_unreachable", "OC is offline; uninstall cannot confirm authority revocation. Reconnect and retry; recovery state was retained.")
            effects.disconnect(endpoint)
            state = _empty_state()
            _write_json(root / "state.json", state)
    # Do not probe a stopped local brain or a successfully revoked connection.
    # This stable result is also consumed by native installer lifecycle hooks.
    snapshot = {
        "mode": state["mode"], "endpoint": state["endpoint"], "phase": state["phase"],
        "agents": list(state["agents"]),
        "execution": {"enabled": False, "owned": state["executionReceipt"] is not None,
                      "status": "disabled", "hostOnline": False, "machineLinked": False},
        "local": {"installed": previous_mode == "create", "live": False, "ready": False},
    }
    return {"prepared": True, "safeToUninstall": True, "dataPreserved": True,
            "previousMode": previous_mode,
            "authority": "preserved" if previous_mode == "create" else "revoked" if previous_mode == "join" else "absent",
            "state": snapshot}


def _handle(action, inputs, root, effects):
    state = _load_state(root)
    if action == "disconnect-view":
        if (state["mode"] == "join" and not state["viewerOnly"]) or state["agents"] or state["executionEnabled"] or state["executionReceipt"]:
            fail("legacy_connection", "Legacy desktop-owned Agent enrollment was preserved. Use its explicit cleanup instead of browser-view disconnection.")
        action = "disconnect"
    if state["viewerOnly"] and action in {"connect-agent", "enable-execution", "disable-execution"}:
        fail("viewer_scope", "This desktop connection is browser-only. Run Agent enrollment on the Agent's own machine.")
    if state.get("installerImage"):
        effects._installer_values = {"installerImage": state["installerImage"], "installerVersion": state["installerVersion"]}
    if action == "prepare-uninstall":
        if inputs.get("confirmed") is not True:
            fail("confirmation_required", "This action requires input.confirmed to be true.")
        return _prepare_uninstall(state, root, effects)
    if action == "status":
        return _snapshot(state, effects)
    if action == "account-service":
        return effects.account_service(Path(state["instanceRoot"]) if state["mode"] == "create" else None)
    if action == "doctor":
        result = _snapshot(state, effects)
        if state["mode"] == "join":
            result["doctor"] = {"read_only": True, "reachable": effects.probe(state["endpoint"]),
                                "localBrainRequired": False}
        else:
            target = Path(state["instanceRoot"]) if state["mode"] == "create" else root / "instance"
            result["doctor"] = effects.doctor(target, {})
        return result
    if action == "connect-view":
        endpoint = endpoint_origin(inputs.get("endpoint"))
        if state["mode"] == "create" or (state["mode"] == "join" and state["endpoint"] != endpoint):
            fail("brain_conflict", "Disconnect the current view explicitly before selecting another OC.")
        if state["mode"] == "join" and not state["viewerOnly"]:
            fail("legacy_connection", "Existing desktop-owned Agent enrollment was preserved. Use its explicit legacy cleanup before replacing this connection.")
        if not effects.probe(endpoint):
            fail("endpoint_unreachable", "The OC endpoint is not reachable; no Brain or Agent configuration was created.")
        state.update(mode="join", endpoint=endpoint, phase="ready", viewerOnly=True)
        _write_json(root / "state.json", state)
        return _snapshot(state, effects)
    if action == "owner-continue":
        if state["mode"] != "create":
            fail("remote_brain", "Only the local Brain can continue its first-owner setup.")
        if effects.begin_owner(Path(state["instanceRoot"])) is None:
            fail("owner_configuration_required", "The installed Brain has no official account configuration.")
        return _snapshot(state, effects)
    if action == "disable-execution" and not state["executionEnabled"] and state["executionReceipt"] is None:
        # Quit must not require a reachable brain/WSL, nor discover or stop an
        # unrelated user Host when this facade never enabled execution.
        return {
            "mode": state["mode"], "endpoint": state["endpoint"], "phase": state["phase"],
            "agents": list(state["agents"]), "unchanged": True,
            "execution": {"enabled": False, "owned": False, "status": "disabled",
                          "hostOnline": False, "machineLinked": False},
        }
    state["lastError"] = None
    if action in {"create", "join", "enable-execution", "disconnect"} and inputs.get("confirm", inputs.get("confirmed")) is not True:
        fail("confirmation_required", "This action requires input.confirmed to be true.")
    if action == "create":
        if state["mode"] == "join":
            fail("brain_conflict", "This machine joined an OC; disconnect explicitly before creating another brain.")
        if state["mode"] == "create":
            if effects.local_status(Path(state["instanceRoot"])).get("installed"):
                effects.begin_owner(Path(state["instanceRoot"]))
                result = _snapshot(state, effects)
                state["phase"] = result["phase"]
                _write_json(root / "state.json", state)
                return result
            fail("installation_incomplete", "A prior install has an unknown or incomplete outcome; preserve its data and use existing deployment recovery.")
        instance_root = root / "instance"
        if instance_root.exists():
            fail("instance_exists", "An existing local data directory was preserved; it cannot be initialized again.")
        values = effects.prepare_create(instance_root, inputs)
        state.update(mode="create", endpoint="http://127.0.0.1:8787", phase="error",
                     instanceRoot=str(instance_root), instanceId=secrets.token_hex(16),
                     installerImage=values.get("installerImage"), installerVersion=values.get("installerVersion"))
        _write_json(root / "state.json", state)
        effects.install(instance_root, state["instanceId"], values, root / "acquisition")
        result = _snapshot(state, effects)
        if not result["local"]["installed"] or not result["local"]["ready"]:
            fail("installation_not_ready", "Installation has not been verified ready; its local data and recovery state were retained.")
    elif action == "join":
        endpoint = endpoint_origin(inputs.get("endpoint", state["endpoint"]))
        if state["mode"] == "create" or (state["mode"] == "join" and state["endpoint"] != endpoint):
            fail("brain_conflict", "An existing or pending connection cannot silently switch OC.")
        effects.check_connection(endpoint)
        if not effects.probe(endpoint):
            fail("endpoint_unreachable", "The endpoint did not prove reachable OC liveness; no local brain was created.")
        code = inputs.get("authorizationCode", inputs.get("code"))
        if code is not None and (not isinstance(code, str) or not re.fullmatch(r"[A-Z2-9]{4}(?:-[A-Z2-9]{4}){2}", code)):
            fail("invalid_authorization_code", "Use the browser's one-time device authorization code.")
        state.update(mode="join", endpoint=endpoint, phase="authorization-required")
        _write_json(root / "state.json", state)
        authorization = effects.enroll(endpoint, code)
        result = _snapshot(state, effects)
        if authorization is not None:
            result["authorization"] = authorization
    elif action == "disconnect":
        if state["mode"] is None:
            return _snapshot(state, effects)
        if state["viewerOnly"]:
            state = _empty_state()
            _write_json(root / "state.json", state)
            return _snapshot(state, effects)
        if state["mode"] == "create":
            instance_root = Path(state["instanceRoot"])
            local = effects.local_status(instance_root)
            if (instance_root.exists() or local.get("exists")) and not local.get("installed"):
                fail("installation_incomplete", "The incomplete local installation has no verified stopped state; use existing deployment recovery before disconnecting.")
            if local.get("live") or ((instance_root.exists() or local.get("exists")) and not state["stopped"]):
                fail("local_brain_running", "Stop the local brain explicitly before disconnecting; data will be preserved.")
            if not state["agents"] and not state["executionEnabled"] and state["executionReceipt"] is None:
                state = _empty_state()
                _write_json(root / "state.json", state)
                return _snapshot(state, effects)
        receipt = state["executionReceipt"]
        provider = (receipt or {}).get("providerUrl") or effects.execution_metadata(state["endpoint"])["providerUrl"]
        execution = effects.execution_status(provider)
        if state["executionEnabled"] or receipt is not None:
            effects.set_execution(state["endpoint"], False, provider_url=provider, receipt=receipt)
        elif execution["hostOnline"]:
            fail("execution_not_owned", "A pre-existing Host is active; it was not stopped and the connection was retained.")
        effects.disconnect(state["endpoint"])
        state = _empty_state()
        _write_json(root / "state.json", state)
        return _snapshot(state, effects)
    else:
        if state["mode"] is None and action == "disable-execution":
            return _snapshot(state, effects)
        if state["mode"] is None:
            fail("not_configured", "Choose create or join explicitly before this action.")
        endpoint = state["endpoint"]
        if action in {"start", "stop"}:
            if state["mode"] != "create":
                fail("remote_brain", "A joined machine cannot start or stop its remote brain.")
            effects.local_control(Path(state["instanceRoot"]), action == "start")
            state["stopped"] = action == "stop"
        elif action == "disable-execution":
            receipt = state["executionReceipt"]
            if state["executionEnabled"] or receipt is not None:
                effects.set_execution(endpoint, False, provider_url=(receipt or {}).get("providerUrl"), receipt=receipt)
            state["executionEnabled"] = False
        else:
            if action == "connect-agent":
                agent = inputs.get("agent")
                if agent == "claude":
                    agent = "claude-code"
                if agent not in {"mcp", "claude-code", "codex"}:
                    fail("invalid_agent", "Agent must be mcp, claude-code or codex.")
            if not effects.probe(endpoint):
                fail("endpoint_unreachable", "OC is offline; no new local brain or replacement connection was created.")
            if action == "connect-agent" and state["mode"] == "create":
                local = effects.local_status(Path(state["instanceRoot"]))
                if not local.get("ownerReady"):
                    ready = effects.begin_owner(Path(state["instanceRoot"]))
                    if ready is None:
                        fail("owner_configuration_required", "The installed configuration has no official Home for the existing first-owner flow.")
                    if not ready:
                        result = _snapshot(state, effects)
                        state["phase"] = result["phase"]
                        _write_json(root / "state.json", state)
                        return result
            if action == "connect-agent" and inputs.get("code") is not None:
                code = inputs["code"]
                if not isinstance(code, str) or not re.fullmatch(r"[A-Z2-9]{4}(?:-[A-Z2-9]{4}){2}", code):
                    fail("invalid_authorization_code", "Use the browser's one-time device authorization code.")
                effects.enroll(endpoint, code)
            if not effects.authorized(endpoint):
                if action != "connect-agent" or inputs.get("code") is not None:
                    fail("authorization_required", "Complete verified device authorization before this action.")
                authorization = effects.enroll(endpoint)
                result = _snapshot(state, effects)
                if authorization:
                    result["authorization"] = authorization
                state["phase"] = result["phase"]
                _write_json(root / "state.json", state)
                return result
            if action == "connect-agent":
                agent_result = effects.connect_agent(endpoint, agent)
                if agent == "claude-code" and "claude" in state["agents"]:
                    state["agents"].remove("claude")
                if agent not in state["agents"]:
                    state["agents"].append(agent)
                result = _snapshot(state, effects)
                result.update(agent_result)
            elif action == "enable-execution":
                metadata = effects.execution_metadata(endpoint)
                provider_value = inputs.get("providerUrl") or metadata["providerUrl"]
                if provider_value is None:
                    fail("provider_metadata_missing", "The existing Client has no advertised execution provider URL; configure it through the supported Host flow or supply providerUrl explicitly.")
                provider = endpoint_origin(provider_value)
                machine = inputs.get("machineRef") or metadata["machineRef"]
                if machine is None:
                    fail("machine_metadata_missing", "The existing Client has no admitted machine identity; complete device enrollment first.")
                if machine is not None and (not isinstance(machine, str) or not re.fullmatch(r"machine://[a-z0-9][a-z0-9._-]{0,127}", machine)):
                    fail("invalid_machine", "machineRef must identify this enrolled OC machine.")
                if state["executionReceipt"] is not None and provider != state["executionReceipt"]["providerUrl"]:
                    fail("brain_conflict", "An owned Host cannot silently switch provider.")
                effects.prepare_execution(endpoint, provider, machine, state["executionReceipt"])
                # Persist intent before activation; uncertain activation must not
                # look disabled or authorize an unscoped stop on the next launch.
                state["executionEnabled"] = True
                _write_json(root / "state.json", state)
                receipt = effects.set_execution(endpoint, True, provider_url=provider,
                                                machine_ref=machine, receipt=state["executionReceipt"])
                state["executionReceipt"] = receipt
                _write_json(root / "state.json", state)
        if action != "connect-agent":
            result = _snapshot(state, effects)
    state["lastError"] = None
    result.pop("lastError", None)
    state["phase"] = result["phase"]
    _write_json(root / "state.json", state)
    return result


def dispatch(request: Any, effects: Effects | None = None) -> dict[str, Any]:
    """Return one closed, redacted response; failures never include exception text."""
    try:
        if not isinstance(request, dict) or set(request) - {"action", "input", "stateRoot"}:
            fail("invalid_request", "Request fields are action, input and optional absolute stateRoot.")
        action, inputs = request.get("action"), request.get("input", {})
        if not isinstance(action, str) or action not in ACTIONS:
            fail("unknown_action", "Unknown product action.")
        if not isinstance(inputs, dict) or set(inputs) - FIELDS[action]:
            fail("invalid_input", "This action received unsupported input fields.")
        inputs = dict(inputs)
        if "confirmed" in inputs and "confirm" in inputs and inputs["confirmed"] != inputs["confirm"]:
            fail("invalid_input", "Conflicting confirmation fields are not allowed.")
        if "configFile" in inputs:
            if "configPath" in inputs and inputs["configPath"] != inputs["configFile"]:
                fail("invalid_input", "Conflicting configuration paths are not allowed.")
            inputs["configPath"] = inputs.pop("configFile")
        if "authorizationCode" in inputs and "code" in inputs and inputs["authorizationCode"] != inputs["code"]:
            fail("invalid_input", "Conflicting authorization code fields are not allowed.")
        if action in {"create", "join", "connect-view", "disconnect-view", "owner-continue", "enable-execution", "disconnect"} and inputs.get("confirm", inputs.get("confirmed")) is not True:
            fail("confirmation_required", "This action requires input.confirmed to be true.")
        if action == "prepare-uninstall" and inputs.get("confirmed") is not True:
            fail("confirmation_required", "This action requires input.confirmed to be true.")
        root = absolute_path(request.get("stateRoot", str(default_state_root())), "stateRoot")
        effects = effects or Effects()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            if action in {"status", "doctor"}:
                result = _handle(action, inputs, root, effects)
            else:
                with _state_lock(root):
                    try:
                        result = _handle(action, inputs, root, effects)
                    except Exception as error:
                        nonmutating_failures = {
                            "endpoint_unreachable", "brain_conflict", "confirmation_required",
                            "invalid_endpoint", "invalid_input", "invalid_agent",
                            "invalid_authorization_code", "remote_brain", "local_brain_running",
                        }
                        if ((root / "state.json").exists()
                                and (not isinstance(error, FacadeError) or error.code not in nonmutating_failures)):
                            state = _load_state(root)
                            if state["mode"] is not None:
                                if action == "enable-execution" and state["executionEnabled"] and state["executionReceipt"] is None:
                                    discover = getattr(effects, "owned_execution_receipt", None)
                                    if discover is not None:
                                        try:
                                            state["executionReceipt"] = discover(state["endpoint"])
                                        except Exception:
                                            pass
                                    if state["executionReceipt"] is None and _public_error(error)["code"] in {
                                        "prerequisite_missing", "runtime_release_unavailable",
                                        "runtime_release_invalid", "runtime_install_failed",
                                    }:
                                        state["executionEnabled"] = False
                                state["lastError"] = _public_error(error)["code"]
                                state["phase"] = "error"
                                _write_json(root / "state.json", state)
                        raise
        return {"ok": True, "result": result}
    except FacadeError as error:
        return {"ok": False, "error": {"code": error.code, "message": error.message}}
    except (ImportError, ModuleNotFoundError):
        return {"ok": False, "error": {"code": "prerequisite_missing",
                                      "message": "A required packaged Deployment/Distribution dependency is unavailable."}}
    except Exception as error:
        return {"ok": False, "error": _public_error(error)}


def _public_error(error):
    if isinstance(error, FacadeError):
        return {"code": error.code, "message": error.message}
    domain_errors = {
        "AcquisitionError": ("release_acquisition_failed", "The signed release could not be safely acquired or verified."),
        "ReleaseError": ("release_invalid", "The selected release failed the existing manifest/artifact checks."),
        "ConfigError": ("configuration_invalid", "The owner-private configuration failed the selected release contract."),
        "InstallError": ("installation_failed", "The existing guarded installation failed; local data and recovery state were retained."),
        "ServiceControlError": ("service_control_failed", "Installed service control could not prove safe ownership or completion."),
        "InstanceError": ("instance_invalid", "The existing instance ownership or lifecycle state could not be verified."),
    }
    if error.__class__.__module__.startswith("deployment."):
        code, message = domain_errors.get(error.__class__.__name__, ("deployment_failed", "The existing deployment lifecycle failed safely."))
        return {"code": code, "message": message}
    return {"code": "operation_failed",
            "message": "The owned operation failed; existing data, connection and private diagnostics were preserved."}


def main(argv: list[str] | None = None, *, stdin=None, stdout=None, effects=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--mcp-proxy"]:
        for key in ("OC_TOKEN", "OC_ACCOUNT_TOKEN", "OC_APP_BASE_URL", "OC_CLIENT_HOME",
                    "OC_ARCHITECTURE_BASE_URL", "OC_ARCHITECTURE_TOKEN"):
            os.environ.pop(key, None)
        from distribution.client.mcp_bridge import main as proxy
        return proxy(argv[1:])
    output = stdout or sys.stdout
    try:
        if argv == ["--check-bundle"]:
            from desktop.bundle_check import check
            response = {"ok": True, "result": check()}
        elif argv[:1] == ["--prepare-uninstall"]:
            if len(argv) == 1:
                request = {"action": "prepare-uninstall", "input": {"confirmed": True}}
            elif len(argv) == 3 and argv[1] == "--state-root":
                request = {"action": "prepare-uninstall", "input": {"confirmed": True},
                           "stateRoot": argv[2]}
            else:
                fail("invalid_request", "Use --prepare-uninstall with an optional --state-root absolute path.")
            response = dispatch(request, effects)
        elif argv:
            if len(argv) != 2 or argv[0] != "--request-file":
                fail("invalid_request", "Use stdin JSON or --request-file with an absolute private file path.")
            payload = _private_read(absolute_path(argv[1], "Request file"))
        else:
            stream = stdin if stdin is not None else sys.stdin.buffer
            payload = stream.read(MAX_REQUEST + 1)
        if argv != ["--check-bundle"] and argv[:1] != ["--prepare-uninstall"]:
            if not isinstance(payload, bytes) or len(payload) > MAX_REQUEST:
                fail("request_too_large", "Request must not exceed 65536 bytes.")
            response = dispatch(_json(payload), effects)
    except FacadeError as error:
        response = {"ok": False, "error": {"code": error.code, "message": error.message}}
    except Exception as error:
        response = {"ok": False, "error": {
            "code": "bundle_incomplete" if argv == ["--check-bundle"] else "invalid_request",
            "message": f"Native dependency/resource check: {type(error).__name__}: {error}" if argv == ["--check-bundle"] else "The request could not be read safely.",
        }}
    output.write(json.dumps(response, ensure_ascii=True, separators=(",", ":")) + "\n")
    output.flush()
    return 0 if response["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
