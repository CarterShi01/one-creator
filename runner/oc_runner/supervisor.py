"""Bounded Runner supervisor and worker pool.

Only the supervisor polls/claims and mutates local state.  Worker threads own
independent MCP sessions and one Driver execution each.  This keeps capacity,
lease renewal and shutdown policy outside individual Drivers.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import threading
import time


@dataclass
class ActiveRun:
    key: tuple
    project: str
    card: dict
    future: object
    started_at: float
    renew_at: float
    alive_at: float
    renew_error: str = ""
    renew_failures: int = 0
    alive_failures: int = 0
    cancel_event: object = None


class Supervisor:
    def __init__(self, cfg, execute):
        workers = cfg.get("workers") or {}
        self.global_limit = max(1, min(32, int(workers.get("global") or 2)))
        self.project_limit = max(1, min(self.global_limit,
                                        int(workers.get("per_project") or 1)))
        self.renew_seconds = max(5.0, float(workers.get("lease_renew_seconds") or 300))
        self.alive_seconds = max(2.0, float(workers.get("cancel_check_seconds") or 10))
        self.shutdown_grace = max(0.0, float(workers.get("shutdown_grace_seconds") or 30))
        self._execute = execute
        self._projects = cfg.get("projects") or {}
        self._pool = ThreadPoolExecutor(max_workers=self.global_limit,
                                        thread_name_prefix="oc-runner")
        self._active = {}

    def active_count(self, project=None):
        if project is None:
            return len(self._active)
        return sum(1 for run in self._active.values() if run.project == project)

    def status(self):
        """Small, path-free node projection for Brain/Cockpit heartbeats."""
        errors = [run.renew_error for run in self._active.values() if run.renew_error]
        return {
            "capacity": self.global_limit,
            "active": self.active_count(),
            "renew_errors": sum(run.renew_failures for run in self._active.values()),
            "last_error": errors[-1] if errors else "",
        }

    def available(self, project):
        spec = self._projects.get(project) if isinstance(self._projects, dict) else None
        project_limit = self.project_limit
        if isinstance(spec, dict) and spec.get("concurrency") is not None:
            project_limit = max(1, min(self.global_limit, int(spec.get("concurrency") or 1)))
        return max(0, min(self.global_limit - self.active_count(),
                          project_limit - self.active_count(project)))

    def submit(self, cfg, mcp, card, project):
        if self.available(project) <= 0:
            return False
        key = (str(card.get("board") or ""), str(card.get("id") or ""),
               str(card.get("run_id") or ""))
        if key in self._active:
            return False
        worker_mcp = mcp.clone("worker-%s" % card.get("id")) if hasattr(mcp, "clone") else mcp
        started = time.time()
        cancel_event = threading.Event()
        worker_card = dict(card)
        worker_card["_cancel_event"] = cancel_event
        future = self._pool.submit(self._execute, cfg, worker_mcp, worker_card, project)
        self._active[key] = ActiveRun(key, project, dict(card), future, started,
                                      started + self.renew_seconds,
                                      started + self.alive_seconds,
                                      cancel_event=cancel_event)
        return True

    def poll(self, mcp):
        """Renew live leases and return completed ``(run, outcome)`` pairs."""
        now = time.time()
        completed = []
        for key, active in list(self._active.items()):
            if active.future.done():
                try:
                    outcome = active.future.result()
                except Exception as error:  # noqa: BLE001 -- contain one worker failure
                    outcome = {"sig": "failed",
                               "reason": "runner.worker_crashed:%s" % type(error).__name__}
                outcome = dict(outcome or {})
                outcome.setdefault("duration_seconds", round(max(0.0, now - active.started_at), 3))
                if active.renew_error:
                    outcome.setdefault("lease_renew_error", active.renew_error)
                completed.append((active, outcome))
                del self._active[key]
                continue
            if now >= active.alive_at:
                try:
                    alive = mcp.call("work-execution/check-run", {
                        "card_id": active.card.get("id"),
                        "run_id": active.card.get("run_id"),
                        "board": active.card.get("board"),
                    })
                    if isinstance(alive, dict) and alive.get("alive") is False:
                        active.cancel_event.set()
                    active.alive_failures = 0
                except Exception:
                    active.alive_failures += 1
                    if active.alive_failures >= 3:
                        active.cancel_event.set()
                active.alive_at = now + self.alive_seconds
            if now >= active.renew_at:
                try:
                    renewed = mcp.call("work-execution/renew-run", {
                        "card_id": active.card.get("id"),
                        "run_id": active.card.get("run_id"),
                        "board": active.card.get("board"),
                        "runner_id": active.card.get("_runner_id"),
                    })
                    if not isinstance(renewed, dict) or not renewed.get("ok"):
                        active.renew_error = str((renewed or {}).get("reason") or "renew denied")
                        active.renew_failures += 1
                        # A business denial means authority is already lost.
                        active.cancel_event.set()
                    else:
                        active.renew_error = ""
                        active.renew_failures = 0
                except Exception as error:  # transport errors are retried on the next heartbeat
                    active.renew_error = "%s:%s" % (type(error).__name__, error)
                    active.renew_failures += 1
                    if active.renew_failures >= 3:
                        active.cancel_event.set()
                active.renew_at = now + self.renew_seconds
        return completed

    def next_tick_in(self):
        if not self._active:
            return None
        return max(0.05, min(min(run.renew_at, run.alive_at)
                             for run in self._active.values()) - time.time())

    def drain(self, mcp):
        completed = []
        while self._active:
            completed.extend(self.poll(mcp))
            if self._active:
                time.sleep(min(0.1, self.next_tick_in() or 0.1))
        return completed

    def shutdown(self, *, wait=True):
        # Running Python threads cannot be force-killed safely.  Drivers retain
        # their own cancel checks; pending jobs are cancelled and live jobs get
        # the configured grace period through Executor shutdown semantics.
        for active in self._active.values():
            active.cancel_event.set()
        graceful = not wait
        if wait:
            deadline = time.time() + self.shutdown_grace
            while time.time() < deadline:
                if all(active.future.done() for active in self._active.values()):
                    graceful = True
                    break
                time.sleep(0.05)
            if not self._active:
                graceful = True
        # Do not let the Supervisor API block past its declared grace period.
        # Python cannot safely kill a running thread; cooperative Driver cancel
        # remains mandatory, and process-level service managers provide the
        # final hard stop when a vendor call ignores it.
        self._pool.shutdown(wait=bool(wait and graceful), cancel_futures=True)
        return {"graceful": graceful, "active": self.active_count()}


__all__ = ["ActiveRun", "Supervisor"]
