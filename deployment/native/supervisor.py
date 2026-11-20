"""Supervise the native services as one product unit.

One supervisor process per Instance (an exclusive lock enforces it) starts the
services in dependency order, waits for each to become healthy, restarts a
crashed service with exponential backoff, and stops everything in reverse
order on request.  Its observable state is a single JSON document under
``state/native/`` that :mod:`deployment.native.control` reads; a stop is
requested by creating ``state/native/stop-request`` (portable across
platforms, no signals or PIDs need to be trusted).
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from deployment import portable
from deployment.native.services import ServiceSpec
from deployment.native import parent_guard
from deployment.native.winjob import KillOnCloseJob

STATE_SCHEMA = "contextoctopus.native-supervisor/1"
LOCK_FILE = "supervisor.lock"
STATE_FILE = "supervisor.json"
STOP_FILE = "stop-request"
LOG_ROTATE_BYTES = 8 * 1024 * 1024
MAX_FAILURES = 5
FAILURE_WINDOW = 600.0
TICK = 0.5

PHASES = ("starting", "ready", "degraded", "stopping", "stopped", "failed")


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def probe(url: str, timeout: float = 2.0) -> bool:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(urllib.request.Request(url, method="GET"), timeout=timeout) as response:
            return 200 <= response.status < 300
    except (OSError, urllib.error.URLError, ValueError):
        return False


@dataclass
class _Service:
    spec: ServiceSpec
    state: str = "pending"
    process: subprocess.Popen | None = None
    log: Any = None
    started_at: float = 0.0
    healthy_at: float = 0.0
    next_start: float = 0.0
    next_probe: float = 0.0
    probe_failures: int = 0
    restarts: int = 0
    failures: list[float] = field(default_factory=list)
    last_exit: int | None = None

    def describe(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "pid": self.process.pid if self.process and self.process.poll() is None else None,
            "restarts": self.restarts,
            "last_exit": self.last_exit,
        }


def _rotate(path: Path) -> None:
    try:
        if path.stat().st_size < LOG_ROTATE_BYTES:
            return
    except FileNotFoundError:
        return
    previous = path.with_name(path.name + ".1")
    if previous.exists():
        previous.unlink()
    os.replace(path, previous)


def _die_with_parent() -> None:  # pragma: no cover - runs in the forked child
    """Linux: deliver SIGTERM to the service if the supervisor disappears."""
    try:
        import ctypes
        ctypes.CDLL("libc.so.6", use_errno=True).prctl(1, signal.SIGTERM)  # PR_SET_PDEATHSIG
    except (OSError, AttributeError):
        pass


def _command(spec: ServiceSpec, platform: str = sys.platform) -> tuple[str, ...]:
    """What is started for a service: on macOS, the service under its guard."""
    if platform == "darwin":
        return parent_guard.wrap(spec.argv)
    return tuple(spec.argv)


def _spawn(spec: ServiceSpec, log_dir: Path):
    log_path = log_dir / spec.log_file
    _rotate(log_path)
    log = open(log_path, "ab", buffering=0)  # noqa: SIM115 - lifetime = process
    log.write(f"\n=== {_now()} start {spec.name} ===\n".encode())
    options: dict[str, Any] = {}
    if os.name == "nt":  # pragma: no cover - Windows
        options["creationflags"] = (subprocess.CREATE_NEW_PROCESS_GROUP
                                    | getattr(subprocess, "CREATE_NO_WINDOW", 0))
    else:
        options["start_new_session"] = True
        if sys.platform.startswith("linux"):
            options["preexec_fn"] = _die_with_parent
    process = subprocess.Popen(  # noqa: S603 - argv is product-owned
        list(_command(spec)), cwd=str(spec.cwd), env=spec.environment,
        stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
        close_fds=True, **options,
    )
    return process, log


def terminate(process: subprocess.Popen, timeout: float) -> int | None:
    """Stop one process tree: graceful where the platform allows, then force."""
    if process.poll() is not None:
        return process.returncode
    if os.name == "nt":  # pragma: no cover - Windows
        # Console control events cannot reach a windowless process group;
        # SQLite (WAL) is crash-safe, so the whole tree is ended directly.
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                       capture_output=True, check=False, timeout=30)
    else:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    try:
        return process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        if os.name != "nt":
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        try:
            return process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            return None


class Supervisor:
    def __init__(
        self,
        state_dir: Path,
        log_dir: Path,
        specs: tuple[ServiceSpec, ...],
        *,
        prepare: Callable[[], None] | None = None,
        interrupt: Callable[[], bool] | None = None,
        clock: Callable[[], float] = time.monotonic,
        prober: Callable[[str], bool] = probe,
    ) -> None:
        names = [spec.name for spec in specs]
        if len(set(names)) != len(names):
            raise ValueError("service names must be unique")
        for spec in specs:
            unknown = set(spec.depends_on) - set(names)
            if unknown:
                raise ValueError(f"{spec.name} depends on unknown services {sorted(unknown)}")
        self.state_dir = state_dir
        self.log_dir = log_dir
        self.services = {spec.name: _Service(spec) for spec in specs}
        self.order = names
        self.prepare = prepare
        #: Asked once per tick; a true answer stops the unit cleanly so the
        #: caller can change its configuration and run it again.
        self.interrupt = interrupt
        self.interrupted = False
        self.clock = clock
        self.prober = prober
        self.phase = "starting"
        self.error: str | None = None
        self._stop = False
        self._started = _now()
        self._job: KillOnCloseJob | None = None
        self._last_written: str | None = None
        self._was_ready = False

    # ------------------------------------------------------------------ state
    def snapshot(self) -> dict[str, Any]:
        return {
            "schema": STATE_SCHEMA,
            "pid": os.getpid(),
            "phase": self.phase,
            "started_at": self._started,
            "updated_at": _now(),
            "error": self.error,
            "services": {name: self.services[name].describe() for name in self.order},
        }

    def _write_state(self, *, force: bool = False) -> None:
        document = self.snapshot()
        signature = json.dumps({**document, "updated_at": None}, sort_keys=True)
        if not force and signature == self._last_written:
            return
        path = self.state_dir / STATE_FILE
        temporary = path.with_name(f".{path.name}.{os.getpid()}")
        temporary.write_text(json.dumps(document, sort_keys=True, indent=2) + "\n", encoding="utf-8")
        portable.restrict(temporary, 0o600)
        for attempt in range(5):
            try:
                os.replace(temporary, path)
                break
            except PermissionError:
                # Windows refuses to replace a file another process is reading
                # (a status call); the next tick writes again.
                time.sleep(0.05 * (attempt + 1))
        else:
            return
        self._last_written = signature

    # -------------------------------------------------------------- lifecycle
    def request_stop(self, *_: Any) -> None:
        self._stop = True

    @property
    def stop_requested(self) -> bool:
        return self._stop

    def _install_signal_handlers(self) -> None:
        for name in ("SIGTERM", "SIGINT", "SIGBREAK", "SIGHUP"):
            value = getattr(signal, name, None)
            if value is not None:
                try:
                    signal.signal(value, self.request_stop)
                except (ValueError, OSError):
                    pass

    def run(self) -> int:
        """Run until stopped; return 0 on a clean stop, 1 when the unit failed."""
        lock_path = self.state_dir / LOCK_FILE
        stop_path = self.state_dir / STOP_FILE
        with portable.exclusive_lock(lock_path):
            if stop_path.exists():
                stop_path.unlink()
            self._install_signal_handlers()
            self._job = KillOnCloseJob()
            self._write_state(force=True)
            try:
                if self.prepare is not None:
                    self.prepare()
                while not self._stop:
                    if stop_path.exists():
                        self._stop = True
                        break
                    if self.interrupt is not None and self.interrupt():
                        self.interrupted = True
                        break
                    self._tick()
                    self._write_state()
                    if self.phase == "failed":
                        break
                    time.sleep(TICK)
            except Exception as error:  # noqa: BLE001 - reported, then stop
                self.error = f"{type(error).__name__}: {error}"[:500]
                self.phase = "failed"
            finally:
                failed = self.phase == "failed"
                self.phase = "stopping"
                self._write_state(force=True)
                self._stop_all()
                self.phase = "failed" if failed else "stopped"
                self._write_state(force=True)
                if stop_path.exists():
                    # A stop asked for while the services were already going
                    # down still counts: the caller must not run the unit again.
                    self._stop = True
                    stop_path.unlink()
            return 1 if self.phase == "failed" else 0

    def _stop_all(self) -> None:
        for name in reversed(self.order):
            service = self.services[name]
            if service.process is not None:
                service.last_exit = terminate(service.process, service.spec.stop_timeout)
                service.process = None
            if service.log is not None:
                service.log.close()
                service.log = None
            if service.state != "failed":
                service.state = "stopped"

    # ------------------------------------------------------------------- tick
    def _dependencies_healthy(self, service: _Service) -> bool:
        return all(self.services[name].state == "healthy" for name in service.spec.depends_on)

    def _start(self, service: _Service, now: float) -> None:
        service.process, service.log = _spawn(service.spec, self.log_dir)
        if self._job is not None:
            try:
                self._job.assign(service.process.pid)
            except OSError:
                pass
        service.started_at = now
        service.next_probe = now
        service.probe_failures = 0
        service.state = "starting"

    def _record_failure(self, service: _Service, now: float) -> None:
        service.failures = [t for t in service.failures if now - t < FAILURE_WINDOW] + [now]
        if service.log is not None:
            service.log.close()
            service.log = None
        service.process = None
        if not service.spec.restart or len(service.failures) >= MAX_FAILURES:
            service.state = "failed"
            self.error = f"{service.spec.name} failed repeatedly; see its log"
            return
        service.restarts += 1
        service.state = "restarting"
        service.next_start = now + min(60.0, 2.0 ** (len(service.failures) - 1))

    def _tick(self) -> None:
        now = self.clock()
        for name in self.order:
            service = self.services[name]
            process = service.process
            if process is not None and process.poll() is not None:
                service.last_exit = process.returncode
                self._record_failure(service, now)
                continue
            if service.state in {"pending", "restarting"}:
                if now >= service.next_start and self._dependencies_healthy(service):
                    self._start(service, now)
                continue
            if service.state in {"starting", "healthy", "unhealthy"} and now >= service.next_probe:
                self._observe(service, now)
        states = {service.state for service in self.services.values()}
        if "failed" in states:
            self.phase = "failed"
        elif states == {"healthy"}:
            self.phase = "ready"
            self._was_ready = True
        else:
            # Once the unit has been ready, any loss of health is degradation
            # (being repaired), never a fresh start.
            self.phase = "degraded" if self._was_ready else "starting"

    def _observe(self, service: _Service, now: float) -> None:
        spec = service.spec
        if spec.health_url is None:
            # Process liveness is the health of a worker without an endpoint.
            healthy = now - service.started_at >= 3.0
            if healthy and service.state == "starting":
                service.state = "healthy"
                service.healthy_at = now
            service.next_probe = now + 5.0
            return
        healthy = self.prober(spec.health_url)
        if healthy:
            service.probe_failures = 0
            if service.state != "healthy":
                service.state = "healthy"
                service.healthy_at = now
            service.next_probe = now + 10.0
            return
        if service.state == "starting":
            if now - service.started_at > spec.start_timeout:
                terminate(service.process, spec.stop_timeout)
                service.last_exit = service.process.returncode if service.process else None
                self._record_failure(service, now)
            else:
                service.next_probe = now + 1.0
            return
        service.probe_failures += 1
        service.next_probe = now + 5.0
        if service.probe_failures >= 3:
            service.state = "unhealthy"
        if service.probe_failures >= 12:
            # A minute without health: restart the process.
            terminate(service.process, spec.stop_timeout)
            self._record_failure(service, now)


def read_state(state_dir: Path) -> dict[str, Any] | None:
    try:
        document = json.loads((state_dir / STATE_FILE).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(document, dict) or document.get("schema") != STATE_SCHEMA:
        return None
    return document


def is_running(state_dir: Path) -> bool:
    """True while a supervisor holds the Instance lock (no PID is trusted)."""
    path = state_dir / LOCK_FILE
    if not path.exists():
        return False
    try:
        descriptor = os.open(path, portable.no_follow(os.O_RDWR))
    except OSError:
        return False
    try:
        portable.try_lock(descriptor)
    except portable.LockBusy:
        return True
    else:
        portable.unlock(descriptor)
        return False
    finally:
        os.close(descriptor)


__all__ = ["PHASES", "STATE_FILE", "STOP_FILE", "Supervisor", "is_running", "probe",
           "read_state", "terminate"]
