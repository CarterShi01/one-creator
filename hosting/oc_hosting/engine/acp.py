"""The hosting engine: drive local Agents over the Agent Client Protocol (ACP v1).

One Agent subprocess per session, spoken to over its stdin/stdout as
newline-delimited JSON-RPC 2.0, and one reader thread per process that folds
every message into the session's state. The message shapes live in
:mod:`.acp_protocol`; this module only moves them.

* ``open``   — start → ``initialize`` → ``session/new`` (or ``session/load``
  when the Agent supports it and this lease had a session before) →
  ``session/prompt`` with the first message.
* ``send``   — ``session/prompt``; queued until the running turn ends.
* ``answer`` — the response to a pending ``session/request_permission``.
* ``stop``   — ``session/cancel``, then the process ends after two seconds.
* ``state``  — folded from the turn, updates, permission requests and exits.

The component is standard-library only, so this is a small client rather than
the official SDK. Nothing here branches on an Agent id: how to start an Agent
comes from the directory (:mod:`oc_hosting.catalog`).
"""

from __future__ import annotations

import atexit
import itertools
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .. import __version__, catalog
from ..config import write_private
from . import acp_protocol as acp
from .base import (AGENT_EXITED, FAILED, GONE, IDLE, LAUNCH_FAILED, NEEDS_AUTH, PROTOCOL_ERROR,
                   RUNNING, WAITING_INPUT, EngineError, SessionSpec, SessionState)

log = logging.getLogger("oc_hosting.acp")

INITIALIZE_TIMEOUT = 60.0
SESSION_TIMEOUT = 120.0
STOP_GRACE = 2.0
PROBE_MAX_AGE = 300.0
PROBE_STALE_SECONDS = 3600.0
PROBE_DIRECTORY_PREFIX = "oc-hosting-probe-"
#: What ``agents`` reports for one Agent kind on this computer.
INSTALLED, READY, AUTH, VERSION_LOW, LAUNCH, MISSING = (
    "installed", "ready", "needs-auth", "version-too-low", "launch-failed", "not-installed")
AGENT_STATES = (INSTALLED, READY, AUTH, VERSION_LOW, LAUNCH, MISSING)
ADAPTER_SCHEMA = "oc.hosting-adapter/1"


class _RpcError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


class _LaunchError(Exception):
    pass


# ---------------------------------------------------------------- launching
def component_root() -> Path:
    """The installed component's folder (adapters live under it)."""

    configured = os.environ.get("OC_HOSTING_ROOT")
    if configured:
        return Path(configured)
    # <root>/product/oc_hosting/engine/acp.py in a bundle; hosting/ in a checkout.
    return Path(__file__).resolve().parents[2]


def _resolve(executable: str, which=shutil.which) -> list[str] | None:
    """The argv prefix that starts *executable* found on PATH, or None.

    npm installs CLIs on Windows as ``.cmd`` shims, which CreateProcess cannot
    start directly: they run through ``cmd /d /s /c``.
    """

    found = which(executable)
    if not found:
        return None
    if os.name == "nt" and found.lower().endswith((".cmd", ".bat")):
        return [os.environ.get("COMSPEC") or "cmd.exe", "/d", "/s", "/c", found]
    return [found]


def detected(row: dict, which=shutil.which) -> str | None:
    """The first of the row's ``detect`` names on PATH."""

    return next((name for name in row["detect"] if which(name)), None)


def node_command(which=shutil.which) -> tuple[list[str], dict[str, str]]:
    """Node for the bundled adapters: the client's own runtime, else ``node`` on PATH."""

    client = os.environ.get("OC_HOSTING_NODE")
    if client:
        return [client], {"ELECTRON_RUN_AS_NODE": "1"}
    found = _resolve("node", which)
    if not found:
        raise _LaunchError("no Node runtime for the bundled adapter")
    return found, {}


def adapter_entry(name: str, root: Path | None = None) -> Path:
    """``adapters/<name>/adapter.json`` names the script inside that folder."""

    folder = (root or component_root()) / "adapters" / name
    try:
        manifest = json.loads((folder / "adapter.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise _LaunchError(f"adapter {name} is not bundled") from None
    entry = str(manifest.get("entry") or "") if isinstance(manifest, dict) else ""
    if (manifest.get("schema") != ADAPTER_SCHEMA or not entry or Path(entry).is_absolute()
            or ".." in Path(entry).parts):
        raise _LaunchError(f"adapter {name} has an invalid manifest")
    target = folder / entry
    if not target.is_file():
        raise _LaunchError(f"adapter {name} is incomplete")
    return target


def launch_command(row: dict, which=shutil.which, root: Path | None = None) -> tuple[list[str], dict]:
    """The argv and extra environment that start this directory row's Agent in ACP mode."""

    if row["kind"] == "cli":
        prefix = _resolve(row["command"][0], which)
        if not prefix:
            raise _LaunchError(f"{row['command'][0]} is not on PATH")
        return [*prefix, *row["command"][1:], *row["args"]], {}
    node, env = node_command(which)
    variable = row.get("executable_env")
    if variable:
        # Drive the Agent the person installed and signed in, not a bundled copy.
        installed = next((found for name in row.get("detect") or () if (found := _resolve(name, which))), None)
        if not installed:
            raise _LaunchError(f"{row.get('detect')} is not on PATH")
        env = {**env, variable: installed[-1]}
    return [*node, str(adapter_entry(row["adapter"], root)), *row["command"], *row["args"]], env


def bridge_command() -> list[str]:
    """How an Agent starts this component's stdio MCP bridge."""

    configured = os.environ.get("OC_HOSTING_SELF")
    if configured:
        try:
            value = json.loads(configured)
            if isinstance(value, list) and value and all(isinstance(item, str) for item in value):
                return [*value, "mcp-bridge"]
        except ValueError:
            pass
    return [sys.executable, "-s", "-m", "oc_hosting", "mcp-bridge"]


def cleanup_probe_workspaces(*, root: Path | None = None, clock=time.time) -> int:
    """Remove only old, empty probe directories left by transient Windows locks.

    A live or non-empty directory is never touched. Cleanup is deliberately
    best effort: antivirus, an Agent descendant or another OC process may still
    own a handle, and that must not make Agent detection fail again.
    """

    folder = Path(root) if root is not None else Path(tempfile.gettempdir())
    removed = 0
    try:
        candidates = tuple(folder.iterdir())
    except OSError:
        return 0
    cutoff = clock() - PROBE_STALE_SECONDS
    for candidate in candidates:
        if not candidate.name.startswith(PROBE_DIRECTORY_PREFIX):
            continue
        try:
            if candidate.is_symlink() or not candidate.is_dir() or candidate.stat().st_mtime > cutoff:
                continue
            candidate.rmdir()  # Empty only; never erase an Agent-created file.
            removed += 1
        except OSError:
            continue
    return removed


# ---------------------------------------------------------------- connection
class Connection:
    """One Agent process and the JSON-RPC traffic on its stdio."""

    def __init__(self, argv: list[str], env: dict[str, str], cwd: str | None, *,
                 on_request, on_notification, on_exit, popen=subprocess.Popen) -> None:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        try:
            self.process = popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, cwd=cwd, env=env, creationflags=flags)
        except (OSError, ValueError) as error:
            raise _LaunchError(str(error)) from None
        self._ids = itertools.count(1)
        self._pending: dict[int, list] = {}
        self._write_lock = threading.Lock()
        self._on_request, self._on_notification, self._on_exit = on_request, on_notification, on_exit
        self.stderr_tail: deque[str] = deque(maxlen=40)
        self.closed = False
        threading.Thread(target=self._read, name="oc-hosting-acp", daemon=True).start()
        threading.Thread(target=self._drain, name="oc-hosting-acp-err", daemon=True).start()

    # outgoing
    def _write(self, message: dict) -> None:
        line = json.dumps({"jsonrpc": "2.0", **message}, ensure_ascii=False,
                          separators=(",", ":")) + "\n"
        with self._write_lock:
            try:
                self.process.stdin.write(line.encode("utf-8"))
                self.process.stdin.flush()
            except (OSError, ValueError, AttributeError):
                raise _RpcError(-32099, "the Agent process is not accepting input") from None

    def request(self, method: str, params: dict, *, callback=None) -> int:
        """Send a request; *callback(result, error)* runs on the reader thread."""

        number = next(self._ids)
        self._pending[number] = [callback, None]
        try:
            self._write({"id": number, "method": method, "params": params})
        except _RpcError:
            self._pending.pop(number, None)
            raise
        return number

    def call(self, method: str, params: dict, timeout: float) -> dict:
        done = threading.Event()
        box: dict = {}

        def finish(result, error):
            box["result"], box["error"] = result, error
            done.set()

        self.request(method, params, callback=finish)
        if not done.wait(timeout):
            raise _RpcError(-32098, f"{method} timed out")
        if box["error"] is not None:
            error = box["error"]
            raise _RpcError(int(error.get("code") or 0), str(error.get("message") or "error"))
        return box["result"] if isinstance(box["result"], dict) else {}

    def notify(self, method: str, params: dict) -> None:
        self._write({"method": method, "params": params})

    def respond(self, request_id, result: dict | None = None, error: dict | None = None) -> None:
        body: dict = {"id": request_id}
        if error is not None:
            body["error"] = error
        else:
            body["result"] = result
        try:
            self._write(body)
        except _RpcError:
            pass

    # incoming
    def _read(self) -> None:
        stream = self.process.stdout
        try:
            for raw in iter(stream.readline, b""):
                line = raw.decode("utf-8", errors="replace").strip()
                if not line.startswith("{"):
                    continue  # stray output; the protocol lines are objects
                try:
                    message = json.loads(line)
                except ValueError:
                    self._on_exit(PROTOCOL_ERROR)
                    continue
                if not isinstance(message, dict):
                    continue
                self._dispatch(message)
        except (OSError, ValueError):
            pass
        self.closed = True
        for number, (callback, _) in list(self._pending.items()):
            self._pending.pop(number, None)
            if callback:
                callback(None, {"code": -32097, "message": "the Agent process exited"})
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
        self._on_exit(AGENT_EXITED)

    def _dispatch(self, message: dict) -> None:
        method = message.get("method")
        if method and "id" in message:
            try:
                self._on_request(self, message["id"], method, message.get("params") or {})
            except Exception:  # noqa: BLE001 - a bad handler must not kill the reader
                log.exception("handling %s failed", method)
                self.respond(message["id"], error={"code": -32603, "message": "internal error"})
            return
        if method:
            try:
                self._on_notification(method, message.get("params") or {})
            except Exception:  # noqa: BLE001
                log.exception("handling %s failed", method)
            return
        number = message.get("id")
        entry = self._pending.pop(number, None) if isinstance(number, int) else None
        if entry and entry[0]:
            error = message.get("error")
            entry[0](message.get("result"), error if isinstance(error, dict) else None)

    def _drain(self) -> None:
        try:
            for raw in iter(self.process.stderr.readline, b""):
                self.stderr_tail.append(raw.decode("utf-8", errors="replace").rstrip()[:400])
        except (OSError, ValueError):
            pass

    # lifetime
    def close(self, grace: float = STOP_GRACE) -> None:
        try:
            self.process.stdin.close()
        except (OSError, ValueError, AttributeError):
            pass
        try:
            self.process.wait(timeout=grace)
        except subprocess.TimeoutExpired:
            try:
                self.process.kill()
            except OSError:
                pass
            try:
                self.process.wait(timeout=grace)
            except subprocess.TimeoutExpired:
                pass

    @property
    def alive(self) -> bool:
        return self.process.poll() is None and not self.closed


# ---------------------------------------------------------------- session
class _Session:
    def __init__(self, ref: str, spec: SessionSpec) -> None:
        self.ref, self.spec = ref, spec
        self.connection: Connection | None = None
        self.session_id = ""
        self.status = RUNNING
        self.detail = ""
        self.updates = 0
        self.last = ""
        self.request: dict | None = None
        self.request_rpc_id = None
        #: Further permission requests that arrived while one was pending. An
        #: Agent may run tools in parallel and ask for several at once; each is
        #: answered in turn, never dropped (a dropped one leaves the Agent waiting).
        self.waiting_requests: deque[tuple[object, dict]] = deque()
        self.turn_open = False
        self.queue: deque[str] = deque()
        self.stopping = False


class AcpEngine:
    """Sessions of the directory's Agents on this computer."""

    def __init__(self, *, state_dir: Path | None = None, root: Path | None = None,
                 which=shutil.which, popen=subprocess.Popen, clock=time.time) -> None:
        self.state_dir = Path(state_dir) if state_dir else None
        self.root = root
        self.which, self.popen, self.clock = which, popen, clock
        self._sessions: dict[str, _Session] = {}
        self._lock = threading.RLock()
        self._ids = itertools.count(1)
        self._probe: dict[str, dict] = {}
        self._probed_at = 0.0
        self._prefix = f"acp-{os.getpid()}-"
        atexit.register(self.close_all)

    # ------------------------------------------------------------ helpers
    @property
    def _sessions_file(self) -> Path | None:
        return self.state_dir / "acp-sessions.json" if self.state_dir else None

    @property
    def _agents_file(self) -> Path | None:
        return self.state_dir / "agents.json" if self.state_dir else None

    def _remembered(self) -> dict:
        path = self._sessions_file
        if path is None or not path.is_file():
            return {}
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return value if isinstance(value, dict) else {}

    def _remember(self, key: str, value: dict | None) -> None:
        path = self._sessions_file
        if path is None or not key:
            return
        rows = self._remembered()
        if value is None:
            rows.pop(key, None)
        else:
            rows[key] = value
        write_private(path, json.dumps(rows, ensure_ascii=False, indent=1) + "\n")

    def _environment(self, extra: dict) -> dict:
        env = {**os.environ, **extra}
        # Agents and Node speak UTF-8 on every system, whatever the console code page is.
        env.setdefault("PYTHONUTF8", "1")
        env.setdefault("LANG", env.get("LANG") or "C.UTF-8")
        return env

    def _connect(self, row: dict, cwd: str | None, session: _Session | None) -> Connection:
        argv, extra = launch_command(row, self.which, self.root)
        handlers = self._handlers(session)
        return Connection(argv, self._environment(extra), cwd, popen=self.popen, **handlers)

    def _handlers(self, session: _Session | None) -> dict:
        def on_request(connection: Connection, request_id, method: str, params: dict) -> None:
            if method == acp.SESSION_REQUEST_PERMISSION and session is not None:
                with self._lock:
                    if session.stopping:
                        connection.respond(request_id, acp.permission_cancelled())
                        return
                    if session.request is not None:
                        session.waiting_requests.append(
                            (request_id, acp.permission_request(request_id, params)))
                        return
                    session.request = acp.permission_request(request_id, params)
                    session.request_rpc_id = request_id
                    session.status = WAITING_INPUT
                    session.updates += 1
                return
            connection.respond(request_id, error={"code": acp.METHOD_NOT_FOUND,
                                                  "message": f"{method} is not offered"})

        def on_notification(method: str, params: dict) -> None:
            if method == acp.SESSION_UPDATE and session is not None:
                with self._lock:
                    session.updates += 1
                    session.last = acp.update_summary(params)

        def on_exit(reason: str) -> None:
            if session is None:
                return
            with self._lock:
                if session.stopping or session.status == GONE:
                    return
                if reason == PROTOCOL_ERROR or session.status != FAILED:
                    session.status, session.detail = FAILED, reason
                    session.request = None

        return {"on_request": on_request, "on_notification": on_notification, "on_exit": on_exit}

    # ------------------------------------------------------------- probe
    def _probe_one(self, row: dict) -> dict:
        checked = self.clock()
        if not detected(row, self.which):
            return {"state": MISSING, "checked_at": checked}
        try:
            connection = self._connect(row, None, None)
        except _LaunchError as error:
            return {"state": LAUNCH, "checked_at": checked, "reason": str(error)[:200]}
        try:
            result = connection.call(acp.INITIALIZE, acp.initialize_params(__version__),
                                     INITIALIZE_TIMEOUT)
            facts = acp.agent_facts(result)
            version = facts["protocol_version"]
            if not isinstance(version, int) or version < acp.PROTOCOL_VERSION:
                return {"state": VERSION_LOW, "checked_at": checked, "facts": facts}
            # A gated Agent says so on session/new (auth_required). The empty
            # session is never prompted, so nothing is spent. Close the Agent
            # before TemporaryDirectory removes its workspace: Windows refuses
            # to delete a directory still held by a child process.
            with tempfile.TemporaryDirectory(prefix=PROBE_DIRECTORY_PREFIX,
                                             ignore_cleanup_errors=True) as folder:
                try:
                    connection.call(acp.SESSION_NEW, acp.session_new_params(folder, []),
                                    SESSION_TIMEOUT)
                except _RpcError as error:
                    if error.code == acp.AUTH_REQUIRED:
                        return {"state": AUTH, "checked_at": checked, "facts": facts}
                    return {"state": LAUNCH, "checked_at": checked, "facts": facts,
                            "reason": str(error)[:200]}
                finally:
                    connection.close(0.5)
            return {"state": READY, "checked_at": checked, "facts": facts}
        except _RpcError as error:
            if error.code == acp.AUTH_REQUIRED:
                return {"state": AUTH, "checked_at": checked}
            return {"state": LAUNCH, "checked_at": checked, "reason": str(error)[:200]}
        finally:
            connection.close(0.5)

    def _probe_safely(self, row: dict) -> dict:
        """Keep one broken Agent from erasing every other detection result."""

        checked = self.clock()
        try:
            return self._probe_one(row)
        except Exception as error:  # noqa: BLE001 - this is the per-Agent fault boundary
            log.exception("checking Agent %s failed", row.get("id"))
            return {"state": LAUNCH, "checked_at": checked,
                    "reason": f"{type(error).__name__}: {error}"[:200]}

    def probe(self, *, force: bool = False) -> dict[str, dict]:
        """Start each installed Agent once, read what it says, close it; cached briefly."""

        with self._lock:
            fresh = self._probe and self.clock() - self._probed_at < PROBE_MAX_AGE
            if fresh and not force:
                return dict(self._probe)
        cleanup_probe_workspaces(clock=self.clock)
        rows = catalog.hosting_agents()
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = dict(zip((row["id"] for row in rows), pool.map(self._probe_safely, rows)))
        with self._lock:
            self._probe, self._probed_at = results, self.clock()
        if self._agents_file is not None:
            try:
                write_private(self._agents_file, json.dumps(results, ensure_ascii=False, indent=1) + "\n")
            except OSError:
                # The receipt is diagnostic cache, not authority. A transient
                # disk/AV lock must not turn valid live checks into ten unknowns.
                log.exception("saving the Agent check receipt failed")
        return dict(results)

    def ensure_ready(self) -> None:
        try:
            catalog.hosting_agents()
        except catalog.CatalogError as error:
            raise EngineError(str(error)) from None
        self.probe()

    def agents(self) -> dict[str, str]:
        return {agent: row["state"] for agent, row in self.probe().items()}

    def describe(self) -> dict:
        return {"engine": "acp", "protocol": acp.PROTOCOL_VERSION,
                "sessions": len(self._sessions)}

    def _mark(self, agent: str, state: str) -> None:
        with self._lock:
            if agent in self._probe:
                self._probe[agent] = {**self._probe[agent], "state": state, "checked_at": self.clock()}

    # -------------------------------------------------------------- verbs
    def _servers(self, spec: SessionSpec, facts: dict) -> list[dict]:
        if facts.get("mcp_http"):
            return [acp.http_mcp_server(spec.mcp_url, spec.mcp_token)]
        # The Agent does not take HTTP MCP: give it this component's stdio bridge.
        env = {"OC_HOSTING_MCP_URL": spec.mcp_url, "OC_HOSTING_MCP_TOKEN": spec.mcp_token}
        for name in ("PYTHONPATH", "PYTHONNOUSERSITE", "PYTHONHOME"):
            if os.environ.get(name):
                env[name] = os.environ[name]
        return [acp.stdio_mcp_server(bridge_command(), env)]

    def open(self, spec: SessionSpec) -> str:
        row = catalog.entry(spec.agent)
        if row is None:
            raise EngineError(f"{spec.agent} is not in the Agent directory")
        ref = self._prefix + str(next(self._ids))
        session = _Session(ref, spec)
        with self._lock:
            self._sessions[ref] = session
        try:
            connection = self._connect(row, spec.workspace, session)
        except _LaunchError as error:
            log.warning("starting %s failed: %s", spec.agent, error)
            self._fail(session, LAUNCH_FAILED)
            self._mark(spec.agent, LAUNCH)
            return ref
        session.connection = connection
        key = spec.labels.get("oc.lease", "")
        try:
            facts = acp.agent_facts(connection.call(
                acp.INITIALIZE, acp.initialize_params(__version__), INITIALIZE_TIMEOUT))
            servers = self._servers(spec, facts)
            earlier = self._remembered().get(key) if key else None
            loaded = False
            if (facts["load_session"] and isinstance(earlier, dict)
                    and earlier.get("agent") == spec.agent and earlier.get("session_id")
                    and earlier.get("workspace") == spec.workspace):
                try:
                    connection.call(acp.SESSION_LOAD, acp.session_load_params(
                        str(earlier["session_id"]), spec.workspace, servers), SESSION_TIMEOUT)
                    session.session_id, loaded = str(earlier["session_id"]), True
                except _RpcError as error:
                    if error.code == acp.AUTH_REQUIRED:
                        raise
                    log.info("session/load failed (%s); starting a new session", error)
            if not loaded:
                created = connection.call(acp.SESSION_NEW,
                                          acp.session_new_params(spec.workspace, servers),
                                          SESSION_TIMEOUT)
                session.session_id = str(created.get("sessionId") or "")
                if not session.session_id:
                    raise _RpcError(-32096, "session/new returned no sessionId")
                mode = acp.asking_mode(created) if spec.ask_permissions else None
                if mode:
                    try:
                        connection.call(acp.SESSION_SET_MODE,
                                        acp.set_mode_params(session.session_id, mode),
                                        SESSION_TIMEOUT)
                    except _RpcError as error:
                        if error.code == acp.AUTH_REQUIRED:
                            raise
                        log.warning("could not switch %s to its asking mode: %s",
                                    spec.agent, error)
        except _RpcError as error:
            detail = NEEDS_AUTH if error.code == acp.AUTH_REQUIRED else (
                AGENT_EXITED if not connection.alive else PROTOCOL_ERROR)
            log.warning("opening a %s session failed: %s", spec.agent, error)
            self._fail(session, detail)
            if detail == NEEDS_AUTH:
                self._mark(spec.agent, AUTH)
            connection.close(0.5)
            return ref
        if key:
            self._remember(key, {"agent": spec.agent, "session_id": session.session_id,
                                 "workspace": spec.workspace, "ref": ref,
                                 "labels": dict(spec.labels)})
        self._prompt(session, spec.first_message)
        return ref

    def _fail(self, session: _Session, detail: str) -> None:
        with self._lock:
            session.status, session.detail, session.request = FAILED, detail, None

    def _prompt(self, session: _Session, text: str) -> None:
        def finished(result, error) -> None:
            with self._lock:
                session.turn_open = False
                if session.stopping or session.status == GONE:
                    return
                if error is not None:
                    code = int(error.get("code") or 0)
                    session.status = FAILED
                    session.detail = (NEEDS_AUTH if code == acp.AUTH_REQUIRED else
                                      AGENT_EXITED if code == -32097 else PROTOCOL_ERROR)
                    if session.detail == NEEDS_AUTH:
                        self._mark(session.spec.agent, AUTH)
                    return
                session.request, session.request_rpc_id = None, None
                session.updates += 1
                session.last = "turn " + str((result or {}).get("stopReason") or "end_turn")[:40]
                if session.queue:
                    following = session.queue.popleft()
                else:
                    session.status = IDLE
                    return
            self._prompt(session, following)

        with self._lock:
            session.turn_open, session.status = True, RUNNING
            session.updates += 1
        try:
            session.connection.request(acp.SESSION_PROMPT,
                                       acp.prompt_params(session.session_id, text), callback=finished)
        except _RpcError:
            self._fail(session, AGENT_EXITED)

    def _get(self, ref: str) -> _Session:
        with self._lock:
            session = self._sessions.get(ref)
        if session is None:
            raise EngineError(f"no session {ref}")
        return session

    def send(self, ref: str, text: str) -> None:
        session = self._get(ref)
        with self._lock:
            if session.status == FAILED or session.connection is None:
                raise EngineError(f"session {ref} has failed")
            if session.turn_open:
                session.queue.append(text)
                return
        self._prompt(session, text)

    def answer(self, ref: str, request_id: str, choice: str) -> None:
        """Answer the pending permission request; an empty *choice* cancels it."""

        session = self._get(ref)
        with self._lock:
            if session.request is None or session.request.get("id") != str(request_id):
                raise EngineError("that permission request is no longer pending")
            rpc_id = session.request_rpc_id
            valid = {option["id"] for option in session.request.get("options") or ()}
            session.request, session.request_rpc_id = None, None
            if session.waiting_requests:
                session.request_rpc_id, session.request = session.waiting_requests.popleft()
                session.status = WAITING_INPUT
            else:
                session.status = RUNNING if session.turn_open else IDLE
            session.updates += 1
        result = (acp.permission_selected(choice) if choice and choice in valid
                  else acp.permission_cancelled())
        session.connection.respond(rpc_id, result)

    def stop(self, ref: str) -> None:
        with self._lock:
            session = self._sessions.pop(ref, None)
        if session is None:
            return
        with self._lock:
            session.stopping = True
            pending, session.request = session.request_rpc_id, None
            queued = [rpc for rpc, _request in session.waiting_requests]
            session.waiting_requests.clear()
            session.status = GONE
        connection = session.connection
        if connection is None:
            return
        for rpc in ([pending] if pending is not None else []) + queued:
            connection.respond(rpc, acp.permission_cancelled())
        if session.session_id:
            try:
                connection.notify(acp.SESSION_CANCEL, acp.cancel_params(session.session_id))
            except _RpcError:
                pass
        threading.Thread(target=connection.close, args=(STOP_GRACE,), daemon=True,
                         name="oc-hosting-acp-stop").start()

    def forget(self, labels: dict[str, str]) -> None:
        """The lease ended: its session is not loaded again."""

        self._remember(labels.get("oc.lease", ""), None)

    def state(self, ref: str) -> SessionState:
        with self._lock:
            session = self._sessions.get(ref)
            if session is None:
                return SessionState(GONE)
            return SessionState(session.status, activity=f"{session.updates}:{session.last}",
                                detail=session.detail,
                                request=dict(session.request) if session.request else None)

    def find(self, labels: dict[str, str]) -> str | None:
        key = labels.get("oc.lease", "")
        row = self._remembered().get(key) if key else None
        ref = row.get("ref") if isinstance(row, dict) else None
        with self._lock:
            session = self._sessions.get(ref) if ref else None
            if session and session.connection is not None and session.connection.alive:
                return ref
        return None

    def close_all(self) -> None:
        for ref in list(self._sessions):
            self.stop(ref)


__all__ = ["AGENT_STATES", "AcpEngine", "Connection", "adapter_entry", "bridge_command",
           "component_root", "detected", "launch_command", "node_command"]
