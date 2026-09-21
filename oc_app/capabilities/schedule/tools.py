"""Contexture projection of ScheduleAPI."""

from contexture import Tool

from oc_app.capabilities.access import services


class ListSchedule(Tool):
    def __init__(self): super().__init__(name="list-schedule", description="List the caller's scheduled jobs without prompt or script bodies.", read_only=True)
    async def invoke(self): return await services(self).schedule_api.list_schedules()


class GetSchedule(Tool):
    def __init__(self): super().__init__(name="get-schedule", description="Read one owned schedule, including its prompt or script body.", read_only=True)
    async def invoke(self, job_id: str): return await services(self).schedule_api.get_schedule(job_id)


class ScheduleRuns(Tool):
    def __init__(self): super().__init__(name="schedule-runs", description="List output metadata for one owned schedule.", read_only=True)
    async def invoke(self, job_id: str, offset: int = 0, limit: int = 50):
        return await services(self).schedule_api.schedule_runs(job_id, offset, limit)


class ScheduleRunOutput(Tool):
    def __init__(self): super().__init__(name="schedule-run-output", description="Read one owned schedule run output.", read_only=True)
    async def invoke(self, job_id: str, filename: str):
        return await services(self).schedule_api.schedule_run_output(job_id, filename)


class CreateSchedule(Tool):
    def __init__(self): super().__init__(name="create-schedule", description="Create a founder-owned unattended schedule.")
    async def invoke(self, prompt: str, schedule: str, *, name: str | None = None,
                     deliver: str | None = None, skills: list[str] | None = None,
                     model: str | None = None, provider: str | None = None):
        return await services(self).schedule_api.create_schedule(
            prompt=prompt, schedule=schedule, name=name, deliver=deliver,
            skills=skills, model=model, provider=provider)


class UpdateSchedule(Tool):
    def __init__(self): super().__init__(name="update-schedule", description="Patch allowed fields on one owned schedule.")
    async def invoke(self, job_id: str, updates: dict):
        return await services(self).schedule_api.update_schedule(job_id, updates)


class DeleteSchedule(Tool):
    def __init__(self): super().__init__(name="delete-schedule", description="Delete one owned schedule; historical outputs remain provider-owned.")
    async def invoke(self, job_id: str): return await services(self).schedule_api.delete_schedule(job_id)


class PauseSchedule(Tool):
    def __init__(self): super().__init__(name="pause-schedule", description="Pause one owned schedule.")
    async def invoke(self, job_id: str, reason: str | None = None):
        return await services(self).schedule_api.pause_schedule(job_id, reason)


class ResumeSchedule(Tool):
    def __init__(self): super().__init__(name="resume-schedule", description="Resume one owned schedule.")
    async def invoke(self, job_id: str): return await services(self).schedule_api.resume_schedule(job_id)


class RunScheduleNow(Tool):
    def __init__(self): super().__init__(name="run-schedule-now", description="Start one owned schedule run without blocking the request.")
    async def invoke(self, job_id: str): return await services(self).schedule_api.run_schedule_now(job_id)


class ScheduleStatus(Tool):
    def __init__(self): super().__init__(name="schedule-status", description="Read this process's in-flight status for an owned schedule.", read_only=True)
    async def invoke(self, job_id: str | None = None):
        return await services(self).schedule_api.schedule_status(job_id)


__all__ = [
    "CreateSchedule", "DeleteSchedule", "GetSchedule", "ListSchedule",
    "PauseSchedule", "ResumeSchedule", "RunScheduleNow", "ScheduleRunOutput",
    "ScheduleRuns", "ScheduleStatus", "UpdateSchedule",
]
