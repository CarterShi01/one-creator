"""Narrow direct client for one automated Omnigent Session.

Session CRUD goes through OC Runtime.  Once OC returns a managed binding, this
client talks directly to the Omnigent authority for snapshot/items and
elicitation resolution; terminal/chat/files are never proxied through OC App.
"""

from __future__ import annotations

import json
import contextlib
import hashlib
from io import BytesIO
import math
import os
import socket
import stat
import tempfile
import time
import tarfile
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterable

import yaml


class RuntimeClientError(RuntimeError):
    pass


class RuntimeUnavailable(RuntimeClientError):
    pass


class RuntimeUnauthorized(RuntimeClientError):
    pass


class RuntimeGone(RuntimeClientError):
    pass


def _url(value: object) -> str:
    text = str(value or "").strip().rstrip("/")
    parsed = urllib.parse.urlsplit(text)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("runtime.server_url must be an absolute http(s) URL")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("runtime.server_url must not contain credentials or query")
    return text


def _private_path(value: object, *, label: str) -> str:
    configured = str(value or "").strip()
    if not configured:
        return ""
    path = os.path.abspath(os.path.expanduser(configured))
    try:
        metadata = os.stat(path)
    except OSError as error:
        raise RuntimeUnauthorized(f"Omnigent {label} is unreadable") from error
    if not stat.S_ISREG(metadata.st_mode):
        raise RuntimeUnauthorized(f"Omnigent {label} must be a regular file")
    if metadata.st_mode & 0o077:
        raise RuntimeUnauthorized(f"Omnigent {label} must be mode 600")
    if hasattr(os, "geteuid") and metadata.st_uid != os.geteuid():
        raise RuntimeUnauthorized(f"Omnigent {label} must be owned by the Runner user")
    return path


def _plain_token(runtime: dict) -> str:
    configured = str(runtime.get("token_file") or "").strip()
    if not configured:
        return ""
    path = _private_path(configured, label="token file")
    try:
        with open(path, encoding="utf-8") as stream:
            token = stream.read(16_385).strip()
    except OSError as error:
        raise RuntimeUnauthorized("Omnigent token file is unreadable") from error
    if not token or len(token) > 16_384:
        raise RuntimeUnauthorized("Omnigent token file has an invalid value")
    return token


def _read_auth_file(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as stream:
            raw = stream.read(262_145)
        if len(raw) > 262_144:
            raise RuntimeUnauthorized("Omnigent auth file exceeds size limit")
        value = json.loads(raw)
    except RuntimeUnauthorized:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise RuntimeUnauthorized("Omnigent auth file is invalid") from error
    if not isinstance(value, dict):
        raise RuntimeUnauthorized("Omnigent auth file has an invalid shape")
    return value


@contextlib.contextmanager
def _auth_file_lock(path: str):
    lock_path = os.path.splitext(path)[0] + ".lock"
    descriptor = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        os.fchmod(descriptor, stat.S_IRUSR | stat.S_IWUSR)
        try:
            import fcntl
        except ImportError:  # pragma: no cover - Windows uses atomic replace without advisory lock
            fcntl = None
        if fcntl is not None:
            fcntl.flock(descriptor, fcntl.LOCK_EX)
        try:
            yield
        finally:
            if fcntl is not None:
                fcntl.flock(descriptor, fcntl.LOCK_UN)
    finally:
        os.close(descriptor)


def _write_auth_file(path: str, value: dict) -> None:
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=os.path.dirname(path),
            prefix=".auth_tokens.", suffix=".tmp", delete=False,
        ) as stream:
            temporary = stream.name
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, stat.S_IRUSR | stat.S_IWUSR)
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary is not None:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(temporary)


def _oauth_refresh(base_url: str, refresh_token: str, timeout: float, transport=None) -> dict:
    body = urllib.parse.urlencode({
        "grant_type": "refresh_token", "refresh_token": refresh_token,
    }).encode()
    headers = {
        "Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded",
        "User-Agent": "oc-runner-omnigent/1",
    }
    try:
        if transport is not None:
            status, payload = transport("POST", base_url + "/oauth/token", headers, timeout, body)
        else:
            request = urllib.request.Request(
                base_url + "/oauth/token", method="POST", headers=headers, data=body,
            )
            with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
                status = int(response.status)
                payload = response.read(65_537)
    except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as error:
        raise RuntimeUnauthorized("Omnigent credential refresh failed") from error
    if status != 200 or len(payload) > 65_536:
        raise RuntimeUnauthorized("Omnigent credential refresh was rejected")
    try:
        value = json.loads(payload)
    except (UnicodeError, json.JSONDecodeError) as error:
        raise RuntimeUnauthorized("Omnigent credential refresh returned invalid JSON") from error
    if not isinstance(value, dict):
        raise RuntimeUnauthorized("Omnigent credential refresh returned an invalid shape")
    return value


def _auth_file_token(runtime: dict, base_url: str, timeout: float, transport=None) -> str:
    path = _private_path(runtime.get("auth_file"), label="auth file")
    minimum = max(30.0, min(float(runtime.get("refresh_min_seconds") or 90), 600.0))

    def selected(data: dict) -> tuple[dict, str, float, str]:
        entry = data.get(base_url.rstrip("/"))
        if not isinstance(entry, dict) or entry.get("auth_type") == "databricks":
            raise RuntimeUnauthorized("Omnigent auth file has no login grant for this Server")
        token = entry.get("token")
        expires = entry.get("expires_at")
        refresh = entry.get("refresh_token")
        if not isinstance(token, str) or not token or len(token) > 16_384:
            raise RuntimeUnauthorized("Omnigent auth entry has no valid access token")
        if not isinstance(expires, (int, float)) or not math.isfinite(float(expires)):
            raise RuntimeUnauthorized("Omnigent auth entry has no valid expiry")
        return entry, token, float(expires), refresh if isinstance(refresh, str) else ""

    data = _read_auth_file(path)
    _entry, token, expires, refresh = selected(data)
    if expires - time.time() > minimum:
        return token
    if not refresh or len(refresh) > 16_384:
        if expires > time.time():
            return token
        raise RuntimeUnauthorized("Omnigent login grant expired; run omnigent login again")
    with _auth_file_lock(path):
        data = _read_auth_file(path)
        entry, token, expires, refresh = selected(data)
        if expires - time.time() > minimum:
            return token
        try:
            payload = _oauth_refresh(base_url, refresh, timeout, transport)
        except RuntimeUnauthorized:
            if expires > time.time():
                return token
            raise
        access = payload.get("access_token")
        rotated = payload.get("refresh_token")
        if not isinstance(access, str) or not access or len(access) > 16_384:
            raise RuntimeUnauthorized("Omnigent refresh returned no usable access token")
        if not isinstance(rotated, str) or not rotated:
            rotated = refresh
        try:
            lifetime = float(payload.get("expires_in") or 3600)
        except (TypeError, ValueError):
            lifetime = 3600.0
        if not math.isfinite(lifetime) or not 60 <= lifetime <= 86_400:
            lifetime = 3600.0
        entry.update({
            "token": access, "refresh_token": rotated,
            "expires_at": time.time() + lifetime,
        })
        data[base_url.rstrip("/")] = entry
        _write_auth_file(path, data)
        return access


_SIGNAL_EVENTS = frozenset({
    "session.status",
    "response.completed", "response.failed", "response.cancelled", "response.incomplete",
    "response.elicitation_request", "response.elicitation_resolved",
    "response.output_item.done",
})
_MAX_SSE_FRAME_BYTES = 256 * 1024
_MAX_SSE_READ_BYTES = 1024 * 1024


class OmnigentSessionClient:
    def __init__(self, runtime: dict, *, transport=None, stream_transport=None,
                 oauth_transport=None) -> None:
        self.base_url = _url(runtime.get("server_url"))
        self.timeout = max(1.0, min(float(runtime.get("timeout_seconds") or 15), 60.0))
        if runtime.get("token_file") and runtime.get("auth_file"):
            raise RuntimeUnauthorized("configure only one Omnigent credential source")
        self._runtime = dict(runtime)
        self._transport = transport
        self._stream_transport = stream_transport
        self._oauth_transport = oauth_transport

    def _bearer(self) -> str:
        if self._runtime.get("auth_file"):
            return _auth_file_token(
                self._runtime, self.base_url, self.timeout, self._oauth_transport,
            )
        return _plain_token(self._runtime)

    def _request(self, method: str, path: str, *, params: dict | None = None,
                 body: dict | None = None, benign_statuses: set[int] | None = None) -> dict:
        query = urllib.parse.urlencode({key: value for key, value in (params or {}).items()
                                        if value is not None})
        url = self.base_url + path + (("?" + query) if query else "")
        headers = {"Accept": "application/json", "User-Agent": "oc-runner-omnigent/1"}
        token = self._bearer()
        if token:
            headers["Authorization"] = "Bearer " + token
        raw = None
        if body is not None:
            raw = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
            headers["Content-Type"] = "application/json"
        try:
            if self._transport is not None:
                status, payload = self._transport(method, url, headers, self.timeout, raw)
            else:
                request = urllib.request.Request(url, method=method, headers=headers, data=raw)
                with urllib.request.urlopen(request, timeout=self.timeout) as response:  # noqa: S310
                    status = int(response.status)
                    payload = response.read(2 * 1024 * 1024 + 1)
        except urllib.error.HTTPError as error:
            status, payload = error.code, b"{}"
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as error:
            raise RuntimeUnavailable(f"Omnigent transport failed:{type(error).__name__}") from error
        if status in set(benign_statuses or ()):
            return {}
        if status in {401, 403}:
            raise RuntimeUnauthorized("Omnigent rejected Runner session credential")
        if status == 404:
            raise RuntimeGone("Omnigent Session is gone")
        if status < 200 or status >= 300:
            raise RuntimeUnavailable(f"Omnigent returned HTTP {status}")
        if len(payload) > 2 * 1024 * 1024:
            raise RuntimeUnavailable("Omnigent snapshot exceeded size limit")
        try:
            value = json.loads(payload or b"{}")
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise RuntimeUnavailable("Omnigent returned invalid JSON") from error
        if not isinstance(value, dict):
            raise RuntimeUnavailable("Omnigent returned a non-object")
        return value

    def _request_bytes(self, method: str, path: str) -> bytes:
        """Read one bounded non-JSON public resource with the same auth seam."""
        url = self.base_url + path
        headers = {"Accept": "application/gzip", "User-Agent": "oc-runner-omnigent/1"}
        token = self._bearer()
        if token:
            headers["Authorization"] = "Bearer " + token
        try:
            if self._transport is not None:
                status, payload = self._transport(method, url, headers, self.timeout, None)
            else:
                request = urllib.request.Request(url, method=method, headers=headers)
                with urllib.request.urlopen(request, timeout=self.timeout) as response:  # noqa: S310
                    status = int(response.status)
                    payload = response.read(2 * 1024 * 1024 + 1)
        except urllib.error.HTTPError as error:
            status, payload = error.code, b""
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as error:
            raise RuntimeUnavailable(f"Omnigent transport failed:{type(error).__name__}") from error
        if status in {401, 403}:
            raise RuntimeUnauthorized("Omnigent rejected Runner session credential")
        if status == 404:
            raise RuntimeGone("Omnigent Session is gone")
        if status < 200 or status >= 300:
            raise RuntimeUnavailable(f"Omnigent returned HTTP {status}")
        if len(payload) > 2 * 1024 * 1024:
            raise RuntimeUnavailable("Omnigent Agent bundle exceeded size limit")
        return bytes(payload)

    def health(self) -> dict:
        # Delegated device grants deliberately cannot call /api/version; the
        # public health route is inside their fail-closed sessions allow-list.
        return self._request("GET", "/health")

    def host_harness_health(self, *, host_ref: str, harness_ref: str) -> dict:
        """Verify the live Host/Harness placement without a shared Agent.

        Automated OC Sessions upload an immutable session-scoped Agent at
        create time, so readiness must not depend on a mutable global Agent
        catalog entry.  Manual/template Sessions can still use
        :meth:`placement_health` below.
        """
        for label, value in (("host_ref", host_ref), ("harness_ref", harness_ref)):
            if not value or len(value) > 256:
                raise ValueError(f"runtime.{label} is invalid")
        host = self._request(
            "GET", "/v1/hosts/" + urllib.parse.quote(host_ref, safe=""),
        )
        if str(host.get("status") or "").lower() != "online":
            raise RuntimeUnavailable("Omnigent placement Host is not online")
        readiness = host.get("configured_harnesses")
        if not isinstance(readiness, dict):
            raise RuntimeUnavailable("Omnigent Host Harness readiness is unknown")
        state = readiness.get(harness_ref)
        if state is not True:
            reason = state if state in {
                "binary-missing", "needs-auth", "version-too-low",
            } else "unavailable"
            raise RuntimeUnavailable(f"Omnigent Harness is not ready ({reason})")
        return {"host_status": "online", "harness": harness_ref}

    def placement_health(self, *, host_ref: str, harness_ref: str,
                         agent_ref: str, agent_version: int) -> dict:
        """Fail closed before a Card claim when its exact placement is unusable."""
        placement = self.host_harness_health(host_ref=host_ref, harness_ref=harness_ref)
        if not agent_ref or len(agent_ref) > 256:
            raise ValueError("runtime.agent_ref is invalid")
        agents = self._request("GET", "/v1/agents", params={"limit": 1000})
        rows = agents.get("data")
        if not isinstance(rows, list) or len(rows) > 1000:
            raise RuntimeUnavailable("Omnigent Agent inventory has an invalid shape")
        selected = next(
            (row for row in rows if isinstance(row, dict) and row.get("id") == agent_ref),
            None,
        )
        if selected is None:
            raise RuntimeGone("configured Omnigent Agent is unavailable")
        if str(selected.get("harness") or "") != harness_ref:
            raise RuntimeUnavailable("configured Omnigent Agent/Harness placement disagrees")
        if selected.get("version") != agent_version:
            raise RuntimeUnavailable("configured Omnigent Agent version disagrees")
        return {**placement, "agent_available": True, "agent_version": agent_version}

    def bound_agent_health(self, session_ref: str, *, agent_ref: str,
                           harness_ref: str, agent_version: int,
                           agent_bundle_sha256: str, agent_spec_revision: str,
                           agent_policy_revision: str, agent_policy: dict) -> dict:
        """Re-check the Agent actually bound to a created/resumed Session."""
        value = self._request(
            "GET", "/v1/sessions/" + urllib.parse.quote(session_ref, safe="") + "/agent",
        )
        if value.get("id") != agent_ref:
            raise RuntimeUnavailable("Omnigent Session is bound to an unexpected Agent")
        if value.get("version") != agent_version:
            raise RuntimeUnavailable("Omnigent Session Agent version disagrees")
        if str(value.get("harness") or "") != harness_ref:
            raise RuntimeUnavailable("Omnigent Session Agent/Harness placement disagrees")
        bundle = self._request_bytes(
            "GET", "/v1/sessions/" + urllib.parse.quote(session_ref, safe="")
            + "/agent/contents",
        )
        if hashlib.sha256(bundle).hexdigest() != agent_bundle_sha256:
            raise RuntimeUnavailable("Omnigent Session Agent bundle digest disagrees")
        try:
            with tarfile.open(fileobj=BytesIO(bundle), mode="r:gz") as archive:
                members = archive.getmembers()
                normalized = {}
                for item in members:
                    name = item.name
                    while name.startswith("./"):
                        name = name[2:]
                    if name in {"config.yaml", "AGENTS.md"}:
                        if name in normalized:
                            raise ValueError("duplicate semantic member")
                        normalized[name] = item
                config_member = normalized.get("config.yaml")
                instructions_member = normalized.get("AGENTS.md")
                if (config_member is None or instructions_member is None
                        or not config_member.isfile() or not instructions_member.isfile()
                        or config_member.size > 262_144 or instructions_member.size > 262_144):
                    raise ValueError("invalid semantic members")
                config_stream = archive.extractfile(config_member)
                instructions_stream = archive.extractfile(instructions_member)
                if config_stream is None or instructions_stream is None:
                    raise ValueError("missing semantic stream")
                config_bytes = config_stream.read(262_145)
                instructions_bytes = instructions_stream.read(262_145)
                config_text = config_bytes.decode("utf-8")
                instructions = instructions_bytes.decode("utf-8")
                config = yaml.safe_load(config_text)
        except (tarfile.TarError, OSError, UnicodeError, yaml.YAMLError, ValueError) as error:
            raise RuntimeUnavailable("Omnigent Session Agent bundle is not inspectable") from error
        if not isinstance(config, dict):
            raise RuntimeUnavailable("Omnigent Session Agent config has an invalid shape")
        canonical = ("config.yaml\0" + config_text + "AGENTS.md\0" + instructions).encode()
        actual_revision = "omnigent-agent-spec/1:" + hashlib.sha256(canonical).hexdigest()
        if actual_revision != agent_spec_revision:
            raise RuntimeUnavailable("Omnigent Session Agent semantic revision disagrees")
        params = config.get("params") if isinstance(config.get("params"), dict) else {}
        if params.get("oc_policy_revision") != agent_policy_revision:
            raise RuntimeUnavailable("Omnigent Session Agent policy revision disagrees")
        executor = config.get("executor") if isinstance(config.get("executor"), dict) else {}
        executor_config = (
            executor.get("config") if isinstance(executor.get("config"), dict) else {}
        )
        os_env = config.get("os_env") if isinstance(config.get("os_env"), dict) else {}
        sandbox = os_env.get("sandbox") if isinstance(os_env.get("sandbox"), dict) else {}
        if (sandbox.get("type") not in {"linux_bwrap", "darwin_seatbelt"}
                or sandbox.get("read_paths") != ["."]
                or executor_config.get("harness") != harness_ref):
            raise RuntimeUnavailable("Omnigent Session Agent sandbox/Harness ceiling disagrees")
        write_paths = sandbox.get("write_paths")
        actual_policy = {
            "version": 1,
            "filesystem": (
                "workspace-write" if write_paths == ["."] else "read-only"
                if write_paths == [] else "invalid"
            ),
            # Native coding Harnesses intrinsically expose their own shell.
            "shell": executor.get("type") == "omnigent",
            "network": sandbox.get("allow_network"),
        }
        expected_policy = {
            key: agent_policy.get(key)
            for key in ("version", "filesystem", "shell", "network")
        }
        if actual_policy != expected_policy:
            raise RuntimeUnavailable("Omnigent Session Agent effective policy disagrees")
        return {
            "agent_ref": agent_ref, "agent_version": agent_version,
            "agent_bundle_sha256": agent_bundle_sha256, "harness": harness_ref,
            "agent_spec_revision": agent_spec_revision,
            "agent_policy_revision": agent_policy_revision,
        }

    def snapshot(self, session_ref: str) -> dict:
        return self._request("GET", "/v1/sessions/" + urllib.parse.quote(session_ref, safe=""),
                             params={"include_items": "false", "include_liveness": "true",
                                     "refresh_state": "false"})

    def items(self, session_ref: str, *, order: str = "desc", limit: int = 100) -> list[dict]:
        if order not in {"asc", "desc"} or not 1 <= int(limit) <= 100:
            raise ValueError("runtime Session item page is invalid")
        value = self._request(
            "GET", "/v1/sessions/" + urllib.parse.quote(session_ref, safe="") + "/items",
            params={"limit": int(limit), "order": order},
        )
        rows = value.get("data")
        return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []

    @staticmethod
    def _user_message_text(item: dict) -> str | None:
        data = item.get("data") if isinstance(item.get("data"), dict) else item
        if str(data.get("role") or "") != "user":
            return None
        content = data.get("content")
        if isinstance(content, str):
            return content
        if not isinstance(content, list):
            return ""
        return "".join(
            str(part.get("text") or "")
            for part in content
            if isinstance(part, dict) and part.get("type") in {"input_text", "text"}
        )

    def ensure_runner(self, session_ref: str, *, host_ref: str, workspace: str) -> dict:
        """Bind exactly one Host runner, adopting only the expected placement.

        Omnigent's launch endpoint owns the atomic ``runner_id IS NULL`` CAS.
        A lost HTTP response is reconciled from the authoritative Session row;
        this method never clears or replaces an unexpected binding.
        """
        if not session_ref or len(session_ref) > 256:
            raise ValueError("runtime Session ref is invalid")
        if not host_ref or len(host_ref) > 256:
            raise ValueError("runtime Host ref is invalid")
        if not workspace or not workspace.startswith("/") or len(workspace) > 4096:
            raise ValueError("runtime workspace must be an absolute Host path")

        def bound(snapshot: dict) -> dict | None:
            runner_ref = str(snapshot.get("runner_id") or "")
            if not runner_ref:
                return None
            if str(snapshot.get("host_id") or "") != host_ref:
                raise RuntimeUnavailable("Omnigent Session runner is bound to an unexpected Host")
            actual_workspace = str(snapshot.get("workspace") or "")
            if actual_workspace and actual_workspace != workspace:
                raise RuntimeUnavailable("Omnigent Session runner has an unexpected workspace")
            return {"runner_id": runner_ref, "status": "bound", "recovered": True}

        existing = bound(self.snapshot(session_ref))
        if existing is not None:
            return existing
        try:
            receipt = self._request(
                "POST", "/v1/hosts/" + urllib.parse.quote(host_ref, safe="") + "/runners",
                body={"session_id": session_ref, "workspace": workspace},
            )
        except RuntimeUnavailable:
            recovered = bound(self.snapshot(session_ref))
            if recovered is not None:
                return recovered
            raise
        runner_ref = receipt.get("runner_id")
        status = receipt.get("status")
        if (not isinstance(runner_ref, str) or not runner_ref or len(runner_ref) > 256
                or status not in {"launching", "online", "bound"}):
            raise RuntimeUnavailable("Omnigent runner launch returned an invalid receipt")
        authoritative = bound(self.snapshot(session_ref))
        if authoritative is None or authoritative["runner_id"] != runner_ref:
            raise RuntimeUnavailable(
                "Omnigent runner launch receipt disagrees with the authoritative Session"
            )
        return {"runner_id": runner_ref, "status": status, "recovered": False}

    def ensure_initial_message(self, session_ref: str, message: str, *, may_send: bool) -> dict:
        """Submit a first user turn once, or reconcile it by exact content.

        The fixed upstream API has no client idempotency key for an event.  OC
        Runner therefore persists a pre-send checkpoint and, after any crash or
        unknown response, accepts only one exact transcript match.  It never
        guesses that an empty transcript means a prior send failed.
        """
        if not message or len(message) > 131_072:
            raise ValueError("runtime initial message is invalid")

        def reconcile() -> dict | None:
            rows = self.items(session_ref, order="asc", limit=100)
            user_messages = [self._user_message_text(row) for row in rows]
            user_messages = [value for value in user_messages if value is not None]
            matches = [value for value in user_messages if value == message]
            if len(matches) == 1 and len(user_messages) == 1:
                return {
                    "queued": True, "recovered": True,
                    "message_sha256": hashlib.sha256(message.encode()).hexdigest(),
                }
            if user_messages:
                raise RuntimeUnavailable(
                    "Omnigent Session transcript is not the expected single initial message"
                )
            return None

        recovered = reconcile()
        if recovered is not None:
            return recovered
        if not may_send:
            raise RuntimeUnavailable(
                "Omnigent initial message outcome is unknown; automatic replay is forbidden"
            )
        body = {
            "type": "message",
            "data": {"role": "user", "content": [
                {"type": "input_text", "text": message},
            ]},
        }
        try:
            receipt = self._request(
                "POST", "/v1/sessions/" + urllib.parse.quote(session_ref, safe="") + "/events",
                body=body,
            )
        except RuntimeUnavailable:
            recovered = reconcile()
            if recovered is not None:
                return recovered
            raise RuntimeUnavailable(
                "Omnigent initial message outcome is unknown; automatic replay is forbidden"
            ) from None
        if (receipt.get("queued") is not True
                or not isinstance(receipt.get("item_id"), str)
                or not receipt.get("item_id")):
            raise RuntimeUnavailable("Omnigent initial message was not durably queued")
        return {
            "queued": True, "item_id": receipt["item_id"], "recovered": False,
            "message_sha256": hashlib.sha256(message.encode()).hexdigest(),
        }

    def wait_for_signal(self, session_ref: str, *, timeout_seconds: float = 20.0) -> dict | None:
        """Wait for one lifecycle/HITL SSE frame, then let the caller reconcile.

        Omnigent's stream is live-tail only.  This method therefore never
        treats a frame as durable truth: the Runner re-reads the Session
        snapshot after every signal/drop.  Heartbeats, presence and resource
        frames are intentionally ignored.
        """
        if not session_ref or len(session_ref) > 256:
            raise ValueError("runtime Session ref is invalid")
        # Unit transports that only model JSON requests retain the old polling
        # seam.  Stream-specific tests inject a stream transport explicitly.
        if self._transport is not None and self._stream_transport is None:
            return None
        url = (self.base_url + "/v1/sessions/"
               + urllib.parse.quote(session_ref, safe="") + "/stream")
        headers = {
            "Accept": "text/event-stream",
            "Cache-Control": "no-cache",
            "User-Agent": "oc-runner-omnigent/1",
        }
        token = self._bearer()
        if token:
            headers["Authorization"] = "Bearer " + token
        timeout = max(1.0, min(float(timeout_seconds), 60.0))
        response = None
        try:
            if self._stream_transport is not None:
                status, content_type, lines = self._stream_transport(url, headers, timeout)
            else:
                request = urllib.request.Request(url, method="GET", headers=headers)
                response = urllib.request.urlopen(request, timeout=timeout)  # noqa: S310
                status = int(response.status)
                content_type = str(response.headers.get("Content-Type") or "")
                lines = response
            if status in {401, 403}:
                raise RuntimeUnauthorized("Omnigent rejected Runner session credential")
            if status == 404:
                raise RuntimeGone("Omnigent Session is gone")
            if status < 200 or status >= 300:
                raise RuntimeUnavailable(f"Omnigent stream returned HTTP {status}")
            if "text/event-stream" not in content_type.lower():
                raise RuntimeUnavailable("Omnigent stream returned a non-SSE response")
            return self._first_signal(lines)
        except urllib.error.HTTPError as error:
            if error.code in {401, 403}:
                raise RuntimeUnauthorized("Omnigent rejected Runner session credential") from error
            if error.code == 404:
                raise RuntimeGone("Omnigent Session is gone") from error
            raise RuntimeUnavailable(f"Omnigent stream returned HTTP {error.code}") from error
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as error:
            # A quiet stream timeout is a normal reconciliation edge, not a
            # failed Session.  Transport disconnects are likewise recovered by
            # the next authoritative snapshot.
            return None
        finally:
            if response is not None:
                response.close()

    @staticmethod
    def _first_signal(lines: Iterable[bytes]) -> dict | None:
        event_name = ""
        data_lines: list[str] = []
        frame_bytes = 0
        total_bytes = 0

        def finish() -> dict | None:
            nonlocal event_name, data_lines, frame_bytes
            raw_data = "\n".join(data_lines)
            name = event_name
            event_name, data_lines, frame_bytes = "", [], 0
            if raw_data == "[DONE]":
                return {"type": "stream.done"}
            if name not in _SIGNAL_EVENTS:
                return None
            try:
                value = json.loads(raw_data)
            except json.JSONDecodeError as error:
                raise RuntimeUnavailable("Omnigent stream returned invalid JSON") from error
            if not isinstance(value, dict):
                raise RuntimeUnavailable("Omnigent stream returned a non-object frame")
            value.setdefault("type", name)
            return value

        for raw_line in lines:
            if not isinstance(raw_line, bytes):
                raise RuntimeUnavailable("Omnigent stream returned non-byte data")
            total_bytes += len(raw_line)
            frame_bytes += len(raw_line)
            if total_bytes > _MAX_SSE_READ_BYTES or frame_bytes > _MAX_SSE_FRAME_BYTES:
                raise RuntimeUnavailable("Omnigent stream exceeded Runner bounds")
            try:
                line = raw_line.decode("utf-8").rstrip("\r\n")
            except UnicodeDecodeError as error:
                raise RuntimeUnavailable("Omnigent stream returned invalid UTF-8") from error
            if not line:
                signal = finish()
                if signal is not None:
                    return signal
                continue
            if line.startswith(":"):
                continue
            field, separator, value = line.partition(":")
            if separator and value.startswith(" "):
                value = value[1:]
            if field == "event":
                event_name = value
            elif field == "data":
                data_lines.append(value)
        if event_name or data_lines:
            return finish()
        return None

    def resolve_elicitation(self, session_ref: str, elicitation_ref: str, *,
                            accepted: bool, content: dict | None = None) -> dict:
        body = {"action": "accept" if accepted else "decline"}
        if content:
            body["content"] = content
        return self._request(
            "POST", "/v1/sessions/" + urllib.parse.quote(session_ref, safe="")
            + "/elicitations/" + urllib.parse.quote(elicitation_ref, safe="") + "/resolve",
            body=body, benign_statuses={404, 409},
        )


def runtime_config(cfg: dict) -> dict:
    value = cfg.get("runtime") if isinstance(cfg.get("runtime"), dict) else {}
    return dict(value)


__all__ = [
    "OmnigentSessionClient", "RuntimeClientError", "RuntimeGone",
    "RuntimeUnauthorized", "RuntimeUnavailable", "runtime_config",
]
