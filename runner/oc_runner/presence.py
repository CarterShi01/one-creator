"""Runner-owned Activity heartbeat and pre-claim readiness gate.

The Runner remains outbound-only: it reports observed machine state through
OC App's Runner REST contract and never imports Activity's domain or storage.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import os
import threading
from typing import Iterator


@dataclass(frozen=True)
class Readiness:
    ready: bool
    reason: str = ""


def _identity(cfg: dict) -> tuple[str, str]:
    from . import cli

    runner_id = cli.runner_identity(cfg)
    hand_ref = str(cfg.get("hand_ref") or os.environ.get("OC_HAND_REF") or "").strip()
    return runner_id, hand_ref


def validate_identity(cfg: dict) -> None:
    runner_id, hand_ref = _identity(cfg)
    if not str(cfg.get("runner_id") or os.environ.get("OC_RUNNER_ID") or "").strip():
        raise ValueError("enabled Runner requires an explicit stable runner_id")
    if not hand_ref.startswith("hand://"):
        raise ValueError("enabled Runner requires hand_ref=hand://<seat>")
    if "#prefect:" in runner_id:
        raise ValueError("runner_id must not contain the reserved #prefect: marker")


def readiness(cfg: dict, project: str | None = None) -> Readiness:
    """Check every prerequisite that must hold before a Card is claimed."""
    from . import cli
    from .workspace import WorkspaceManager

    selected = cli.DRIVER_REGISTRY.get(cfg.get("driver"))
    if selected is None or not selected.descriptor.runnable:
        return Readiness(False, "runner.driver.unsupported")
    try:
        health = selected.health(cfg)
    except Exception as error:  # noqa: BLE001 -- readiness must fail closed
        return Readiness(False, f"runner.driver.health:{type(error).__name__}")
    if not health.ready:
        return Readiness(False, health.reason or "runner.driver.unhealthy")

    projects = [str(project)] if project else list((cfg.get("projects") or {}).keys())
    if not projects:
        return Readiness(False, "runner.projects.missing")
    manager = WorkspaceManager(cfg)
    for slug in projects:
        workdir = cli.workdir_for(cfg, slug)
        if not workdir:
            return Readiness(False, f"runner.no_workdir:{slug}")
        try:
            manager.preflight(workdir)
        except Exception as error:  # noqa: BLE001 -- expose a safe readiness reason
            return Readiness(False, f"runner.workspace:{slug}:{error}")
    return Readiness(True)


class PresenceReporter:
    """Keep one Runner Activity row fresh for the lifetime of the Worker."""

    def __init__(self, cfg: dict) -> None:
        self.cfg = cfg
        requested = int((cfg.get("presence") or {}).get("heartbeat_seconds") or 30)
        # Activity's Runner freshness window is 90s. Keep enough margin for one
        # transient failure without allowing an accidental hot loop.
        self.interval = max(5, min(requested, 60))
        self.capacity = max(1, min(int((cfg.get("presence") or {}).get("capacity") or 1), 64))
        self._active = 0
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.last_error = ""

    def _payload(self, state: Readiness, *, stopped: bool = False) -> dict:
        from . import cli

        runner_id, hand_ref = _identity(self.cfg)
        with self._lock:
            active = min(self._active, self.capacity)
        driver_name = str(self.cfg.get("driver") or "")
        payload = {
            "node_id": runner_id,
            "kind": "runner",
            "driver": driver_name,
            "executor": str(cli.DRIVER_EXECUTOR.get(driver_name) or ""),
            "hand_ref": hand_ref,
            "projects": sorted(str(value) for value in (self.cfg.get("projects") or {})),
            "capacity": 0 if stopped else self.capacity,
            "active": 0 if stopped else active,
            "health": "blocked" if stopped or not state.ready else "ok",
            "renew_errors": 0 if state.ready and not self.last_error else 1,
            "last_error": ("runner.stopped" if stopped else state.reason or self.last_error)[:500],
        }
        machine_ref = str(os.environ.get("OC_MACHINE_REF") or "").strip()
        if machine_ref:
            payload["machine_ref"] = machine_ref
        return payload

    def report_once(self, *, project: str | None = None, stopped: bool = False) -> Readiness:
        from . import cli

        state = Readiness(False, "runner.stopped") if stopped else readiness(self.cfg, project)
        cli.build_oc_app_client().call("activity/activity-beat", self._payload(state, stopped=stopped))
        self.last_error = ""
        return state

    def _loop(self) -> None:
        while not self._stop.wait(self.interval):
            try:
                self.report_once()
            except Exception as error:  # noqa: BLE001 -- next beat retries naturally
                self.last_error = f"heartbeat:{type(error).__name__}:{error}"[:500]

    def start(self) -> "PresenceReporter":
        # The first report is synchronous. A credential/identity mismatch must
        # stop this Worker before Prefect can schedule a claim.
        self.report_once()
        self._thread = threading.Thread(target=self._loop, name="oc-runner-heartbeat", daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
        try:
            self.report_once(stopped=True)
        except Exception:
            pass

    def change_active(self, delta: int) -> None:
        with self._lock:
            self._active = max(0, min(self.capacity, self._active + int(delta)))
        try:
            self.report_once()
        except Exception as error:  # noqa: BLE001 -- execution truth is Prefect, not telemetry
            self.last_error = f"heartbeat:{type(error).__name__}:{error}"[:500]


_CURRENT: PresenceReporter | None = None


@contextmanager
def reporting(cfg: dict) -> Iterator[PresenceReporter]:
    global _CURRENT
    if _CURRENT is not None:
        raise RuntimeError("Runner presence reporter is already active")
    reporter = PresenceReporter(cfg).start()
    _CURRENT = reporter
    try:
        yield reporter
    finally:
        _CURRENT = None
        reporter.stop()


def preclaim(cfg: dict, project: str) -> Readiness:
    """Refresh presence and return fail-closed readiness for this claim."""
    reporter = _CURRENT or PresenceReporter(cfg)
    return reporter.report_once(project=project)


@contextmanager
def active() -> Iterator[None]:
    reporter = _CURRENT
    if reporter is not None:
        reporter.change_active(1)
    try:
        yield
    finally:
        if reporter is not None:
            reporter.change_active(-1)


__all__ = ["PresenceReporter", "Readiness", "active", "preclaim", "readiness",
           "reporting", "validate_identity"]
