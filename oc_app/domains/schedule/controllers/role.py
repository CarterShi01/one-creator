"""Founder-controlled Schedule tools over the Hermes provider port."""
from __future__ import annotations

import asyncio

from contexture import Role, Tool

from oc_app.external import hermes

from ..errors import CronError
from ..infrastructure import jobs, ownership, run_now


def _configure() -> None:
    jobs.register_cron_jobs(hermes.cron_jobs)
    run_now.register_hermes(hermes.CronProvider)


def _founder(tool: Tool) -> str:
    caller = tool.channels.caller()
    if not caller.founder:
        raise PermissionError("founder role is required for Schedule")
    return caller.principal_id


def _owned(tool: Tool, job_id: str) -> str:
    principal = _founder(tool)
    if not ownership.owned_by(job_id, principal):
        # Same response for an unknown and another owner's job: no enumeration oracle.
        raise KeyError("schedule job not found")
    return principal


async def _invoke(fn, *args):
    _configure()
    try:
        return await asyncio.to_thread(fn, *args)
    except CronError as error:
        return {"ok": False, "error": {"code": error.code, "message": str(error)}}
    except KeyError:
        return {"ok": False, "error": {"code": "not-found", "message": "schedule job not found"}}
    except Exception as error:  # Provider details must never cross the boundary.
        return {"ok": False, "error": {"code": "schedule-provider-unavailable",
                                        "message": f"Schedule provider unavailable: {type(error).__name__}"}}


class ListSchedule(Tool):
    def __init__(self) -> None:
        super().__init__(name="list-schedule", description="List the caller's scheduled jobs without prompt or script bodies.", read_only=True)

    async def invoke(self) -> dict:
        principal = _founder(self)
        def query():
            return [jobs.shape_detail(j) for j in (jobs._jobs().list_jobs(include_disabled=True) or [])
                    if ownership.owned_by(str((jobs._as_dict(j) or {}).get("id") or ""), principal)]
        result = await _invoke(query)
        return result if isinstance(result, dict) and result.get("ok") is False else {"ok": True, "jobs": result}


class GetSchedule(Tool):
    def __init__(self) -> None: super().__init__(name="get-schedule", description="Read one owned schedule, including its prompt or script body.", read_only=True)
    async def invoke(self, job_id: str) -> dict:
        _owned(self, job_id)
        result = await _invoke(jobs.detail, job_id)
        return result if result.get("ok") is False else {"ok": True, "job": result}


class ScheduleRuns(Tool):
    def __init__(self) -> None: super().__init__(name="schedule-runs", description="List output metadata for one owned schedule.", read_only=True)
    async def invoke(self, job_id: str, offset: int = 0, limit: int = 50) -> dict:
        _owned(self, job_id)
        result = await _invoke(jobs.runs, job_id, offset, limit)
        return result if result.get("ok") is False else {"ok": True, **result}


class ScheduleRunOutput(Tool):
    def __init__(self) -> None: super().__init__(name="schedule-run-output", description="Read one owned schedule run output.", read_only=True)
    async def invoke(self, job_id: str, filename: str) -> dict:
        _owned(self, job_id)
        result = await _invoke(jobs.run_output, job_id, filename)
        return result if result.get("ok") is False else {"ok": True, **result}


class CreateSchedule(Tool):
    def __init__(self) -> None: super().__init__(name="create-schedule", description="Create a founder-owned unattended schedule.")
    async def invoke(self, prompt: str, schedule: str, *, name: str | None = None, deliver: str | None = None,
                     skills: list[str] | None = None, model: str | None = None, provider: str | None = None) -> dict:
        principal = _founder(self)
        result = await _invoke(jobs.create, prompt, schedule, name, deliver, skills, model, provider)
        if result.get("ok") is False:
            return result
        job_id = str(result.get("id") or "")
        if not job_id:
            return {"ok": False, "error": {"code": "schedule-provider-invalid", "message": "provider returned no job id"}}
        await asyncio.to_thread(ownership.claim, job_id, principal)
        return {"ok": True, "job": result}


class UpdateSchedule(Tool):
    def __init__(self) -> None: super().__init__(name="update-schedule", description="Patch allowed fields on one owned schedule.")
    async def invoke(self, job_id: str, updates: dict) -> dict:
        _owned(self, job_id)
        result = await _invoke(jobs.update, job_id, updates)
        return result if result.get("ok") is False else {"ok": True, "job": result}


class DeleteSchedule(Tool):
    def __init__(self) -> None: super().__init__(name="delete-schedule", description="Delete one owned schedule; historical outputs remain provider-owned.")
    async def invoke(self, job_id: str) -> dict:
        _owned(self, job_id)
        result = await _invoke(jobs.delete, job_id)
        if result.get("ok") is False:
            return result
        await asyncio.to_thread(ownership.release, job_id)
        return result


class PauseSchedule(Tool):
    def __init__(self) -> None: super().__init__(name="pause-schedule", description="Pause one owned schedule.")
    async def invoke(self, job_id: str, reason: str | None = None) -> dict:
        _owned(self, job_id)
        result = await _invoke(jobs.pause, job_id, reason)
        return result if result.get("ok") is False else {"ok": True, "job": result}


class ResumeSchedule(Tool):
    def __init__(self) -> None: super().__init__(name="resume-schedule", description="Resume one owned schedule.")
    async def invoke(self, job_id: str) -> dict:
        _owned(self, job_id)
        result = await _invoke(jobs.resume, job_id)
        return result if result.get("ok") is False else {"ok": True, "job": result}


class RunScheduleNow(Tool):
    def __init__(self) -> None: super().__init__(name="run-schedule-now", description="Start one owned schedule run without blocking the request.")
    async def invoke(self, job_id: str) -> dict:
        _owned(self, job_id)
        return await _invoke(run_now.run_now, job_id)


class ScheduleStatus(Tool):
    def __init__(self) -> None: super().__init__(name="schedule-status", description="Read this process's in-flight status for an owned schedule.", read_only=True)
    async def invoke(self, job_id: str | None = None) -> dict:
        if job_id:
            _owned(self, job_id)
        result = await _invoke(run_now.status, job_id)
        return result if result.get("ok") is False else {"ok": True, **result}


class ScheduleRole(Role):
    def __init__(self) -> None:
        super().__init__(name="schedule", description="Own scheduled-work semantics and provider-job ownership.",
                         instructions="Hermes owns physical jobs and delivery; Schedule owns OC authorization and job ownership.",
                         tools=[ListSchedule(), GetSchedule(), ScheduleRuns(), ScheduleRunOutput(), CreateSchedule(),
                                UpdateSchedule(), DeleteSchedule(), PauseSchedule(), ResumeSchedule(), RunScheduleNow(),
                                ScheduleStatus()])
