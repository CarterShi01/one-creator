from contexture import Role

from .tools import (
    CreateSchedule, DeleteSchedule, GetSchedule, ListSchedule, PauseSchedule,
    ResumeSchedule, RunScheduleNow, ScheduleRunOutput, ScheduleRuns,
    ScheduleStatus, UpdateSchedule,
)


class ScheduleRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="schedule",
            description="Own scheduled-work semantics and provider-job ownership.",
            instructions="Hermes owns physical jobs and delivery; Schedule owns OC authorization and job ownership.",
            tools=[ListSchedule(), GetSchedule(), ScheduleRuns(), ScheduleRunOutput(),
                   CreateSchedule(), UpdateSchedule(), DeleteSchedule(), PauseSchedule(),
                   ResumeSchedule(), RunScheduleNow(), ScheduleStatus()],
        )


__all__ = ["ScheduleRole"]
