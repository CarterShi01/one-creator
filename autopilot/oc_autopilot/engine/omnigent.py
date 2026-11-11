"""Omnigent as the Autopilot's local engine.

The Autopilot carries Omnigent and runs it on this machine only: ``omnigent start``
brings up a local server bound to 127.0.0.1 (single user, no login, which is
upstream's loopback default) and registers this machine as its Host.  The
Autopilot then uses the server's public session API:

* open  — ``POST /v1/sessions`` as ``multipart/form-data`` with a session-scoped
  Agent bundle: the Agent's harness (``claude-native``, ``codex``, …,
  ``copilot``) plus one MCP tool ``oc`` pointing at OC.  Built-in Agents are read-only, so the
  bundle is how OC's MCP reaches this session and no other; then
  ``POST /v1/sessions/{id}/events`` sends the first message.
* send  — another ``message`` event.
* stop  — a ``stop_session`` event.
* state — ``GET /v1/sessions/{id}``.
* which Agents are ready — the Host's own ``configured_harnesses`` report
  (``GET /v1/hosts``), never a second detection of our own.

Interface facts come from the provider OC used before ADR 0154 and from the
pinned upstream source (0.14.0); the real-machine run is on the test machine.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import secrets
import tarfile
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit

from ..http import HttpError, json_request, request
from .base import FAILED, GONE, IDLE, RUNNING, WAITING_INPUT, EngineError, SessionSpec, SessionState

#: Every Agent the pinned Omnigent can drive: its harness, its display name, and
#: how "full access" is expressed for it.  Native harnesses run the vendor CLI
#: the person installed and signed in; ``copilot`` uses GitHub's SDK, which the
#: person enables on the machine (``oc-autopilot agents --enable copilot``).
#:
#: Autonomy, from upstream's ``ExecutorSpec.config`` contract: ``permission_mode``
#: ``bypassPermissions`` maps to the claude-native / antigravity-native skip
#: flags; ``yolo`` toggles the codex / cursor bypass (on by default upstream)
#: and is an opt-in for kimi.  The other harnesses follow the Agent's own
#: settings on that machine.
AGENTS: dict[str, dict] = {
    "claude": {"harness": "claude-native", "label": "Claude Code", "autonomy": "permission_mode"},
    # Use the wrapped Codex harness for resident work. Omnigent 0.14's native
    # terminal forwarder does not expose session-scoped bundle tools to Codex;
    # it only sees MCPs from the person's global config. The wrapped harness
    # uses the same signed-in local Codex, while correctly injecting this
    # session's isolated OC MCP tool.
    "codex": {"harness": "codex", "label": "Codex", "autonomy": "yolo"},
    "cursor": {"harness": "cursor-native", "label": "Cursor", "autonomy": "yolo"},
    "opencode": {"harness": "opencode-native", "label": "OpenCode", "autonomy": None},
    "qwen": {"harness": "qwen-native", "label": "Qwen Code", "autonomy": None},
    "kimi": {"harness": "kimi-native", "label": "Kimi", "autonomy": "yolo"},
    "kiro": {"harness": "kiro-native", "label": "Kiro", "autonomy": None},
    "goose": {"harness": "goose-native", "label": "Goose", "autonomy": None},
    "antigravity": {"harness": "antigravity-native", "label": "Antigravity",
                    "autonomy": "permission_mode"},
    "pi": {"harness": "pi-native", "label": "Pi", "autonomy": None},
    "copilot": {"harness": "copilot", "label": "GitHub Copilot", "autonomy": None},
}
HARNESSES = {agent: row["harness"] for agent, row in AGENTS.items()}
# Codex otherwise inherits the model last selected in the person's
# interactive Codex config.  A resident product worker needs a release-tested
# baseline: on this release gpt-6.1-sol currently rejects even a one-line smoke
# prompt while the current Codex default gpt-5.6-sol is healthy.  Keep this in
# one explicit compatibility table so a later Autopilot release can advance it
# deliberately instead of silently changing with a developer workstation.
TESTED_MODELS = {"codex": "gpt-5.6-sol"}
_STATUS = {
    "launching": RUNNING, "running": RUNNING, "waiting": RUNNING, "active": RUNNING,
    "idle": IDLE, "completed": IDLE, "stopped": GONE, "archived": GONE,
    "failed": FAILED, "error": FAILED,
}


#: Runtime settings of the slim build (autopilot/omnigent/upstream.json).
RUNTIME_ENVIRONMENT = {
    "OMNIGENT_NO_UPDATE_CHECK": "1",
    # Autopilot sessions are product workers, not another interactive copy of
    # the person's Codex workspace.  Keep the person's login and provider
    # routing, but do not inherit their selected model, MCP servers, plugins,
    # hooks or global instructions.  Apart from avoiding unrelated startup
    # failures, this lets Codex choose its current supported default instead of
    # pinning every resident worker to a stale/broken interactive selection.
    "HARNESS_CODEX_MINIMAL_CONFIG": "1",
}


def _default_data_dir() -> Path:
    value = os.environ.get("OMNIGENT_DATA_DIR")
    return Path(value).expanduser() if value else Path(os.environ.get("HOME") or Path.home()) / ".omnigent"


def _loopback(url: str) -> str:
    parts = urlsplit(url.rstrip("/"))
    if parts.scheme != "http" or parts.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise EngineError("Omnigent must be reached on this machine only (http://127.0.0.1:…)")
    return url.rstrip("/")


class OmnigentEngine:
    def __init__(self, *, url: str = "", binary: str = "", start: bool = True,
                 full_access: bool = False, data_dir: Path | None = None, timeout: float = 15.0,
                 runner=subprocess.run, sleep=time.sleep) -> None:
        self.full_access = full_access
        #: The Autopilot keeps its own Omnigent data apart from any Omnigent the person runs.
        self.data_dir = Path(data_dir) if data_dir else _default_data_dir()
        self._configured = _loopback(url) if url else ""
        self.url = self._configured
        self.binary = binary
        self.start = start
        self.timeout = timeout
        self._run = runner
        self._sleep = sleep
        self._agents: dict[str, str] = {}
        self._host = ""

    # ------------------------------------------------------------ plumbing
    def _call(self, method: str, path: str, body: dict | None = None,
              params: dict | None = None) -> object:
        if not self.url:
            raise EngineError("Omnigent is not running")
        query = "?" + urlencode(params) if params else ""
        try:
            return json_request(method, self.url + path + query, body=body,
                                headers={"X-Omnigent-Client": "oc-autopilot"}, timeout=self.timeout)
        except HttpError as error:
            if error.status == 404:
                raise KeyError(path) from None
            raise EngineError(f"Omnigent {method} {path.split('?')[0]}: {error} {error.detail()}".strip()) from None

    def _healthy(self, url: str) -> bool:
        try:
            value = json_request("GET", url + "/health", timeout=3)
        except HttpError:
            return False
        return isinstance(value, dict) and str(value.get("status", "ok")).lower() in {"ok", "healthy"}

    def _discover(self) -> str:
        if self._configured:
            return self._configured if self._healthy(self._configured) else ""
        pidfile = self.data_dir / "local_server.pid"
        try:
            lines = pidfile.read_text(encoding="utf-8").split()
            url = f"http://127.0.0.1:{int(lines[1])}"
        except (OSError, IndexError, ValueError):
            return ""
        return url if self._healthy(url) else ""

    def _host_online(self, url: str) -> bool:
        try:
            payload = json_request("GET", url + "/v1/hosts", timeout=3)
        except HttpError:
            return False
        rows = payload.get("hosts") if isinstance(payload, dict) else payload
        return any(isinstance(row, dict) and (
            row.get("online") is True or str(row.get("status", "")).lower() == "online"
        ) for row in rows or ())

    def _omnigent(self) -> str:
        sibling = Path(sys.executable).parent / "omnigent"
        found = self.binary or (str(sibling) if sibling.exists() else "") or shutil.which("omnigent") or ""
        if not found:
            raise EngineError("没有找到 omnigent；请重新运行自动驾驶的安装脚本")
        return found

    # ------------------------------------------------------------- engine
    def ensure_ready(self) -> None:
        url = self._discover()
        if self._configured and not url:
            raise EngineError(f"已配置的 Omnigent 不可达：{self._configured}")
        environment = {key: value for key, value in os.environ.items()
                       if key not in {"OMNIGENT_AUTH_ENABLED", "OMNIGENT_AUTH_PROVIDER"}}
        environment.update(RUNTIME_ENVIRONMENT, OMNIGENT_DATA_DIR=str(self.data_dir))
        if not url and self.start:
            binary = self._omnigent()
            # Start the loopback server first and wait for health before asking
            # the Host daemon to register. On a fresh machine the combined
            # ``omnigent start`` command can time out its Host while the first
            # server boot is still preparing its database.
            result = self._run([binary, "server", "--host", "127.0.0.1", "--no-open", "--background"],
                               capture_output=True, text=True, timeout=180,
                               env=environment)
            if result.returncode != 0:
                tail = (result.stderr or result.stdout or "").strip().splitlines()[-3:]
                raise EngineError("omnigent server 启动失败：" + " / ".join(tail))
            for _ in range(60):
                url = self._discover()
                if url:
                    break
                self._sleep(1)
            if not url:
                raise EngineError("本机的 Omnigent server 没有在 60 秒内就绪")
        if not url:
            raise EngineError("本机的 Omnigent 没有运行")
        if self.start and not self._host_online(url):
            binary = self._omnigent()
            # Never let the person's ~/.omnigent/config.yaml redirect this
            # product-owned Host to an obsolete fixed port. Bind it to the
            # exact healthy server discovered from this Autopilot state root.
            result = self._run([binary, "start", "--server", url, "--non-interactive"],
                               capture_output=True, text=True, timeout=180, env=environment)
            if result.returncode != 0:
                tail = (result.stderr or result.stdout or "").strip().splitlines()[-3:]
                raise EngineError("omnigent Host 启动失败：" + " / ".join(tail))
            for _ in range(60):
                if self._host_online(url):
                    break
                self._sleep(1)
            else:
                raise EngineError("本机的 Omnigent Host 没有在 60 秒内上线")
        self.url = _loopback(url)
        self._host = ""

    def _online_host(self) -> dict:
        payload = self._call("GET", "/v1/hosts")
        rows = payload.get("hosts") if isinstance(payload, dict) else payload
        online = [row for row in rows or () if isinstance(row, dict)
                  and (row.get("online") is True or str(row.get("status", "")).lower() == "online")]
        if not online:
            raise EngineError("Omnigent 里没有在线的本机 Host；运行 omnigent start 后重试")
        return online[0]

    def agents(self) -> dict[str, str]:
        """Each Agent kind and what the Host says about it: ready, binary-missing, needs-auth …"""

        reported = self._online_host().get("configured_harnesses")
        reported = reported if isinstance(reported, dict) else {}
        result = {}
        for agent, row in AGENTS.items():
            value = reported.get(row["harness"])
            result[agent] = ("ready" if value is True else "unavailable" if value in (False, None)
                             else str(value))
        return result

    def _host_id(self) -> str:
        if self._host:
            return self._host
        host = self._online_host()
        self._host = str(host.get("host_id") or host.get("id"))
        return self._host

    def bundle(self, spec: SessionSpec) -> bytes:
        """A session-scoped Agent: one native harness and OC's MCP, nothing else."""

        harness = HARNESSES.get(spec.agent)
        if not harness:
            raise EngineError(f"不支持的 Agent：{spec.agent}")
        executor: dict = {"harness": harness}
        if model := TESTED_MODELS.get(spec.agent):
            executor["model"] = model
        autonomy = AGENTS[spec.agent]["autonomy"]
        if autonomy == "permission_mode":
            if self.full_access:
                executor["permission_mode"] = "bypassPermissions"
            elif spec.agent == "claude":
                executor["permission_mode"] = "auto"
        elif autonomy == "yolo":
            executor["yolo"] = bool(self.full_access)
        config = {
            "spec_version": 1, "name": f"oc_autopilot_{spec.agent}",
            "description": "OC Autopilot: one unattended OC Task.",
            "executor": {"type": "omnigent", "config": executor},
            "os_env": {
                "type": "caller_process",
                "cwd": ".",
                "sandbox": {
                    "type": "none",
                    # Omnigent deliberately filters the Host environment for
                    # each runner. Declare this one non-secret behavior switch
                    # so the Codex harness actually receives it.
                    "env_passthrough": ["HARNESS_CODEX_MINIMAL_CONFIG"],
                },
            },
            "tools": {"oc": {
                "type": "mcp", "url": spec.mcp_url, "timeout": 30,
                "description": "ContextOctopus Work: the Task this session holds.",
                "headers": {"Authorization": "Bearer " + spec.mcp_token},
            }},
        }
        # JSON is valid YAML, so the Autopilot needs no YAML library.
        text = json.dumps(config, ensure_ascii=False, indent=1).encode("utf-8")
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
            info = tarfile.TarInfo("config.yaml")
            info.size, info.mode, info.mtime = len(text), 0o600, 0
            archive.addfile(info, io.BytesIO(text))
        return buffer.getvalue()

    def _multipart(self, path: str, metadata: dict, bundle: bytes) -> object:
        boundary = "oc-autopilot-" + secrets.token_hex(12)
        parts = [
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"metadata\"\r\n"
            "Content-Type: application/json\r\n\r\n".encode() + json.dumps(metadata).encode() + b"\r\n",
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"bundle\"; filename=\"agent.tar.gz\"\r\n"
            "Content-Type: application/gzip\r\n\r\n".encode() + bundle + b"\r\n",
            f"--{boundary}--\r\n".encode(),
        ]
        try:
            _, _, raw = request("POST", self.url + path, body=b"".join(parts), timeout=self.timeout,
                                headers={"Content-Type": f"multipart/form-data; boundary={boundary}",
                                         "Accept": "application/json", "X-Omnigent-Client": "oc-autopilot"})
        except HttpError as error:
            raise EngineError(f"Omnigent POST {path}: {error} {error.detail()}".strip()) from None
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise EngineError("Omnigent returned invalid JSON") from None

    def open(self, spec: SessionSpec) -> str:
        metadata: dict = {
            "host_id": self._host_id(), "host_type": "external", "workspace": spec.workspace,
            "title": spec.title[:200], "labels": {"oc.autopilot": "1", **spec.labels},
        }
        if spec.branch:
            metadata["git"] = {"branch_name": spec.branch}
        created = self._multipart("/v1/sessions", metadata, self.bundle(spec))
        ref = (str(created.get("session_id") or created.get("id") or "")
               if isinstance(created, dict) else "")
        if not ref:
            raise EngineError("Omnigent did not return a session id")
        try:
            self.send(ref, spec.first_message)
        except (EngineError, KeyError):
            self.stop(ref)
            raise
        return ref

    def send(self, ref: str, text: str) -> None:
        stable = hashlib.sha256(f"{ref}\0{time.time_ns()}\0{text}".encode()).hexdigest()[:32]
        self._call("POST", f"/v1/sessions/{quote(ref, safe='')}/events", {
            "type": "message",
            "data": {"role": "user", "content": [{"type": "input_text", "text": text}],
                     "stable_id": stable},
        })

    def stop(self, ref: str) -> None:
        try:
            self._call("POST", f"/v1/sessions/{quote(ref, safe='')}/events", {"type": "stop_session"})
        except KeyError:
            return
        except EngineError:
            return

    def state(self, ref: str) -> SessionState:
        try:
            item = self._call("GET", f"/v1/sessions/{quote(ref, safe='')}")
        except KeyError:
            return SessionState(GONE)
        if not isinstance(item, dict):
            return SessionState(FAILED, detail="invalid session")
        if item.get("archived"):
            return SessionState(GONE)
        raw = str(item.get("status") or "").lower()
        status = _STATUS.get(raw, RUNNING)
        pending = item.get("pending_elicitations_count")
        if pending is None and isinstance(item.get("pending_elicitations"), list):
            pending = len(item["pending_elicitations"])
        if pending and status != GONE:
            status = WAITING_INPUT
        detail = raw
        if status == FAILED:
            detail = self._last_words(ref) or raw
        return SessionState(status, activity=str(item.get("updated_at") or ""), detail=detail)

    def _last_words(self, ref: str) -> str:
        """The session's last assistant or error text, so a failure says why."""

        try:
            payload = self._call("GET", f"/v1/sessions/{quote(ref, safe='')}/items",
                                 params={"limit": 10, "order": "desc"})
        except (EngineError, KeyError):
            return ""
        for item in (payload.get("data") if isinstance(payload, dict) else None) or ():
            if not isinstance(item, dict):
                continue
            if item.get("type") == "error":
                return str(item.get("message") or item.get("error") or "error")[:200]
            if item.get("type") == "message" and item.get("role") == "assistant":
                text = "".join(part.get("text", "") for part in item.get("content") or ()
                               if isinstance(part, dict))
                return text.strip().splitlines()[0][:200] if text.strip() else ""
        return ""

    def find(self, labels: dict[str, str]) -> str | None:
        payload = self._call("GET", "/v1/sessions", params={
            "limit": 200, "order": "desc", "sort_by": "created_at", "kind": "any",
        })
        rows = payload.get("data") if isinstance(payload, dict) else None
        for row in rows or ():
            got = row.get("labels") if isinstance(row, dict) else None
            if isinstance(got, dict) and all(got.get(key) == value for key, value in labels.items()):
                return str(row.get("id"))
        return None

    def describe(self) -> dict:
        return {"engine": "omnigent", "url": self.url or None, "binary": shutil.which("omnigent")}


__all__ = ["HARNESSES", "RUNTIME_ENVIRONMENT", "OmnigentEngine"]
