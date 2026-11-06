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
            description="Manage scheduled work and provider jobs.",
            instructions=("The connected external scheduler owns physical jobs and delivery; "
                          "Schedule owns OC authorization and job ownership."),
            tools=[ListSchedule(), GetSchedule(), ScheduleRuns(), ScheduleRunOutput(),
                   CreateSchedule(), UpdateSchedule(), DeleteSchedule(), PauseSchedule(),
                   ResumeSchedule(), RunScheduleNow(), ScheduleStatus()],
        )


__all__ = ["ScheduleRole"]
