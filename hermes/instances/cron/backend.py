"""Thin adapter over Hermes' native cron store and scheduler."""

from __future__ import annotations

from oc_app.modules.schedule.adapters import jobs, run_now as schedule_run_now
from hermes.api import cron_client


class NativeScheduleBackend:
    """Expose one stable OC schedule contract over the pinned Hermes runtime."""

    def __init__(self) -> None:
        jobs.register_cron_jobs(cron_client.cron_jobs)
        schedule_run_now.register_hermes(lambda: cron_client)

    @staticmethod
    def list_jobs() -> list[dict]:
        return [
            jobs.shape_detail(row)
            for raw in (jobs._jobs().list_jobs(include_disabled=True) or [])
            if (row := jobs._as_dict(raw)) is not None
        ]

    detail = staticmethod(jobs.detail)
    runs = staticmethod(jobs.runs)
    run_output = staticmethod(jobs.run_output)
    create = staticmethod(jobs.create)
    update = staticmethod(jobs.update)
    delete = staticmethod(jobs.delete)
    pause = staticmethod(jobs.pause)
    resume = staticmethod(jobs.resume)
    run_now = staticmethod(schedule_run_now.run_now)
    status = staticmethod(schedule_run_now.status)


__all__ = ["NativeScheduleBackend"]
