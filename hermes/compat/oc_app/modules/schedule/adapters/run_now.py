"""Execute immediate job runs and track in-process execution state.

Maintains process-local `_RUNNING` table. Does not deliver results to external channels
(notification logic is upstream). Execution via background thread to avoid blocking MCP server.

See docs/design/20-modules/work.md.
"""
import threading
import time

from hermes.instances.cron.domain import CronAlreadyRunning, CronNotFound
from . import jobs

# job_id → start time (epoch seconds). Process-local only.
_RUNNING = {}
_LOCK = threading.Lock()
_hermes_provider = None


def register_hermes(fn):
    global _hermes_provider
    _hermes_provider = fn if callable(fn) else None


def _hermes():
    if _hermes_provider is None:
        raise RuntimeError("Hermes cron runtime provider is not configured")
    return _hermes_provider()


def _mark_running(job_id):
    with _LOCK:
        _RUNNING[job_id] = time.time()


def _mark_done(job_id):
    with _LOCK:
        _RUNNING.pop(job_id, None)


def is_running(job_id):
    """Return (running, elapsed_seconds) for job_id. Process-local only."""
    with _LOCK:
        started = _RUNNING.get(job_id)
    return (True, time.time() - started) if started is not None else (False, 0.0)


def running():
    """All running jobs in this process: {job_id: elapsed_seconds}."""
    now = time.time()
    with _LOCK:
        return {job_id: round(now - started, 1) for job_id, started in _RUNNING.items()}


def _execute(job):
    """Execute job in background thread and persist output to Hermes cron store."""
    job_id = job.get("id", "")
    jobs = _hermes().cron_jobs()
    try:
        success, output, final_response, error = _hermes().cron_scheduler().run_job(job)
        try:
            jobs.save_job_output(job_id, output)
        except Exception:  # noqa: BLE001  Output save failure should not block last_run mark.
            pass
        # Failed response (no output) indicates error even if execution succeeded.
        if success and not final_response:
            success = False
            error = "Agent completed but produced empty response (model error, timeout, or misconfiguration)"
        jobs.mark_job_run(job_id, success, error)
    except Exception as caught:  # noqa: BLE001  Any exception must be recorded as failed run.
        try:
            jobs.mark_job_run(job_id, False, str(caught))
        except Exception:  # noqa: BLE001
            pass
    finally:
        _mark_done(job_id)


def run_now(job_id):
    """Trigger job execution (fire-and-forget; use status() to poll).

    Uses dedicated background thread to avoid blocking MCP server thread pool.
    """
    value = jobs.check_job_id(job_id)
    job = jobs._as_dict(_hermes().cron_jobs().get_job(value))
    if job is None:
        raise CronNotFound("cron job not found")

    # Check and register under single lock to prevent concurrent duplicate executions.
    with _LOCK:
        started = _RUNNING.get(value)
        if started is not None:
            raise CronAlreadyRunning("cron job is already running in this process")
        _RUNNING[value] = time.time()

    try:
        threading.Thread(target=_execute, args=(job,), daemon=True).start()
    except Exception:
        _mark_done(value)   # Thread creation failed; clear ghost running entry.
        raise
    return {"ok": True, "job_id": value, "status": "running"}


def status(job_id=None):
    """Query running state: specific job if job_id given, else all running in this process."""
    if job_id is None:
        return {"running_here": running()}
    value = jobs.check_job_id(job_id)
    active, elapsed = is_running(value)
    return {"job_id": value, "running_here": active, "elapsed": round(elapsed, 1)}
