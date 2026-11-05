"""Private immediate native runs. No OC service composition required."""
import threading
import time
from . import jobs
from .domain import CronAlreadyRunning, CronNotFound

_RUNNING = {}
_LOCK = threading.Lock()
_hermes_provider = None


def register_hermes(fn):
    global _hermes_provider
    _hermes_provider = fn


def _execute(job):
    provider = _hermes_provider()
    store = provider.cron_jobs()
    from cron.executions import create_execution, mark_execution_running, finish_execution
    execution_id = None
    try:
        execution = create_execution(job["id"], source="manual")
        execution_id = execution["id"]
        mark_execution_running(execution_id)
        success, output, final_response, error = provider.cron_scheduler().run_job(job, execution_id=execution_id)
        # Persistence failure is a failed run, never a fabricated success.
        store.save_job_output(job["id"], output)
        if success and not final_response and not job.get("no_agent"):
            success, error = False, "Agent returned no response"
        store.mark_job_run(job["id"], success, error)
        finish_execution(execution_id, success=success, error=error)
    except Exception as error:
        if execution_id is not None:
            finish_execution(execution_id, success=False, error=type(error).__name__)
        store.mark_job_run(job["id"], False, "provider failed: " + type(error).__name__)
    finally:
        with _LOCK:
            _RUNNING.pop(job["id"], None)


def run_now(job_id):
    value = jobs.check_job_id(job_id)
    job = jobs._as_dict(_hermes_provider().cron_jobs().get_job(value))
    if job is None:
        raise CronNotFound("cron job not found")
    with _LOCK:
        if value in _RUNNING:
            raise CronAlreadyRunning("cron job is already running")
        _RUNNING[value] = time.time()
    try:
        threading.Thread(target=_execute, args=(job,), daemon=True).start()
    except Exception:
        with _LOCK:
            _RUNNING.pop(value, None)
        raise
    return {"ok": True, "job_id": value, "status": "running"}


def status(job_id=None):
    with _LOCK:
        if job_id is None:
            return {"running_here": {key: round(time.time() - start, 1) for key, start in _RUNNING.items()}}
        value = jobs.check_job_id(job_id)
        start = _RUNNING.get(value)
        return {"job_id": value, "running_here": start is not None,
                "elapsed": round(time.time() - start, 1) if start else 0.0}