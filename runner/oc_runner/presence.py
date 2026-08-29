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


def _legacy_routes(cfg: dict) -> dict[str, str]:
    from . import cli

    return {
        project: driver_name
        for project, driver_name in cli.project_drivers(cfg).items()
        if (cli.DRIVER_REGISTRY.get(driver_name) is not None
            and cli.DRIVER_REGISTRY.get(driver_name).descriptor.protocol != "omnigent")
    }


def readiness(cfg: dict, project: str | None = None) -> Readiness:
    """Check every prerequisite that must hold before a Card is claimed."""
    from . import cli
    from .workspace import WorkspaceManager

    projects = [str(project)] if project else list((cfg.get("projects") or {}).keys())
    if not projects:
        return Readiness(False, "runner.projects.missing")
    manager = WorkspaceManager(cfg)
    checked_health: dict[str, Readiness] = {}
    for slug in projects:
        driver_name = cli.driver_for_project(cfg, slug)
        selected = cli.DRIVER_REGISTRY.get(driver_name)
        if selected is None or not selected.descriptor.runnable:
            return Readiness(False, f"runner.driver.unsupported:{driver_name}")
        if driver_name not in checked_health:
            try:
                health = selected.health(cfg)
                checked_health[driver_name] = Readiness(
                    bool(health.ready), health.reason or ""
                )
            except Exception as error:  # noqa: BLE001 -- readiness must fail closed
                checked_health[driver_name] = Readiness(
                    False, f"runner.driver.health:{type(error).__name__}"
                )
        health = checked_health[driver_name]
        if not health.ready:
            return Readiness(False, health.reason or "runner.driver.unhealthy")
        if selected.descriptor.protocol == "omnigent":
            if slug not in {str(value) for value in (cfg.get("runtime") or {}).get("projects") or []}:
                return Readiness(False, f"runner.runtime.project_not_allowed:{slug}")
            workdir = cli.runtime_workdir_for(cfg, slug)
            if not workdir:
                return Readiness(False, f"runner.runtime.no_workspace:{slug}")
            continue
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
        legacy_routes = _legacy_routes(self.cfg)
        driver_names = sorted(set(legacy_routes.values()))
        executors = sorted({
            str(cli.DRIVER_EXECUTOR.get(name) or "") for name in driver_names
        } - {""})
        driver_name = driver_names[0] if len(driver_names) == 1 else "mixed:" + ",".join(driver_names)
        payload = {
            "node_id": runner_id,
            "kind": "runner",
            "driver": driver_name,
            "executor": executors[0] if len(executors) == 1 else "",
            "hand_ref": hand_ref,
            # Linked Omnigent projects are projected by RuntimeActivity and
            # must never be dual-written by this compatibility heartbeat.
            "projects": sorted(legacy_routes),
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

        if stopped:
            state = Readiness(False, "runner.stopped")
        elif project is not None:
            state = readiness(self.cfg, project)
        else:
            # The compatibility Activity row represents legacy projects only.
            # A canary Runtime outage must block its own pre-claim without
            # poisoning still-routable ACP capacity on the same Worker.
            legacy = sorted(_legacy_routes(self.cfg))
            states = [readiness(self.cfg, slug) for slug in legacy]
            state = next((item for item in states if not item.ready), Readiness(True)) \
                if legacy else readiness(self.cfg)
        routed_project = str(project) if project is not None else None
        selected = (
            cli.DRIVER_REGISTRY.get(cli.driver_for_project(self.cfg, routed_project))
            if routed_project is not None else None
        )
        # A linked Omnigent Host is the sole live runtime authority. Keep the
        # Prefect Worker from dual-writing an Activity heartbeat for that seat.
        if (selected is not None and selected.descriptor.protocol == "omnigent") or (
            routed_project is None and not _legacy_routes(self.cfg)
        ):
            self.last_error = ""
            return state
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
        initial = self.report_once()
        if not initial.ready:
            raise RuntimeError(initial.reason or "runner readiness failed")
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
