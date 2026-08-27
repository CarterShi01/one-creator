"""Hermes scheduled-run execution inside the Schedule Provider host."""

import threading
import time

from oc_app.platform.connectors import hermes_cron

from ..domain import ScheduledRunAlreadyRunning, ScheduledRunNotFound, check_id

_RUNNING: dict[str, float] = {}
_LOCK = threading.Lock()


def _as_dict(job):
    if isinstance(job, dict):
        return job
    return dict(vars(job)) if hasattr(job, "__dict__") else None


def _mark_done(job_id: str) -> None:
    with _LOCK:
        _RUNNING.pop(job_id, None)


def _execute(job: dict) -> None:
    job_id = str(job.get("id") or "")
    jobs = hermes_cron.cron_jobs()
    try:
        success, output, final_response, error = hermes_cron.cron_scheduler().run_job(job)
        try:
            jobs.save_job_output(job_id, output)
        except Exception:
            pass
        if success and not final_response:
            success = False
            error = "Agent completed but produced empty response (model error, timeout, or misconfiguration)"
        jobs.mark_job_run(job_id, success, error)
    except Exception as caught:
        try:
            jobs.mark_job_run(job_id, False, str(caught))
        except Exception:
            pass
    finally:
        _mark_done(job_id)


def dispatch(job_id: str) -> dict:
    stable = check_id(job_id, "job_id")
    job = _as_dict(hermes_cron.cron_jobs().get_job(stable))
    if job is None:
        raise ScheduledRunNotFound("cron job not found")
    with _LOCK:
        if stable in _RUNNING:
            raise ScheduledRunAlreadyRunning("cron job is already running in this process")
        _RUNNING[stable] = time.time()
    try:
        threading.Thread(target=_execute, args=(job,), daemon=True,
                         name=f"oc-app-scheduled-run-{stable[-12:]}").start()
    except Exception:
        _mark_done(stable)
        raise
    return {"ok": True, "job_id": stable, "status": "running"}


def status(job_id: str | None = None) -> dict:
    now = time.time()
    with _LOCK:
        if job_id is None:
            return {"running_here": {key: round(now - started, 1)
                                     for key, started in _RUNNING.items()}}
        stable = check_id(job_id, "job_id")
        started = _RUNNING.get(stable)
    return {"job_id": stable, "running_here": started is not None,
            "elapsed": round(now - started, 1) if started is not None else 0.0}


__all__ = ["dispatch", "status"]
