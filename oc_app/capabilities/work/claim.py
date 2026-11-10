"""Agent-facing Tools for holding one Task under an exclusive lease."""

from __future__ import annotations

from contexture import Role, Tool

from oc_app.capabilities.access import services


class RegisterAgent(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="register-agent",
            description="Declare this Agent's kind and how it learns of waiting work; starts a reachability check.",
        )

    async def invoke(self, agent: str, wake: str = "human",
                     heartbeat_minutes: int | None = None, detail: str = "",
                     projects: list[str] | None = None,
                     machine: str | None = None, machine_label: str | None = None,
                     capacity: int | None = None, version: str | None = None,
                     schedules: list[dict] | None = None) -> dict:
        return services(self).work_lease_api.register_agent(
            agent, wake, heartbeat_minutes=heartbeat_minutes, detail=detail,
            projects=projects, machine=machine, machine_label=machine_label,
            capacity=capacity, version=version, schedules=schedules,
        )


class NextTask(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="next-task",
            description="Claim the next automatic Task this Agent may run, or learn why none is offered.",
        )

    async def invoke(self, agent: str, project: str | None = None,
                     wake: str | None = None, heartbeat_minutes: int | None = None,
                     machine: str | None = None, slot: int | None = None) -> dict:
        return services(self).work_lease_api.next_task(
            agent, project, wake=wake, heartbeat_minutes=heartbeat_minutes,
            machine=machine, slot=slot,
        )


class ClaimTask(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="claim-task",
            description="Claim one named ready Task, automatic or manual.",
        )

    async def invoke(self, task_id: str, agent: str, project: str | None = None) -> dict:
        return services(self).work_lease_api.claim_task(task_id, agent, project=project)


class ReportProgress(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="report-progress",
            description="Report one sentence of progress, extend the lease and receive the current instruction.",
        )

    async def invoke(self, lease: str, summary: str, percent: int | None = None,
                     control_revision: int | None = None) -> dict:
        return services(self).work_lease_api.report_progress(
            lease, summary, percent=percent, control_revision=control_revision,
        )


class CheckLease(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="check-lease",
            description="Read the held Task's current instruction and keep the lease alive, without a timeline entry.",
        )

    async def invoke(self, lease: str) -> dict:
        return services(self).work_lease_api.check_lease(lease)


class AskHuman(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="ask-human",
            description="Ask the person a question or for approval and wait for the answer.",
        )

    async def invoke(self, lease: str, question: str,
                     options: list[str] | None = None) -> dict:
        return services(self).work_lease_api.ask_human(lease, question, options=options)


class SubmitTask(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="submit-task",
            description="Finish the held Task once findings and acceptance evidence are published.",
        )

    async def invoke(self, lease: str, summary: str = "") -> dict:
        return services(self).work_lease_api.submit_task(lease, summary)


class ReleaseTask(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="release-task",
            description="Give the held Task back with a reason; blocked keeps it off the queue.",
        )

    async def invoke(self, lease: str, reason: str, blocked: bool = False) -> dict:
        return services(self).work_lease_api.release_task(lease, reason, blocked=blocked)


class ClaimRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="claim",
            description="Claim, report on and submit one Task under an exclusive lease.",
            instructions=(
                "Use this Role when OC work is waiting for an Agent. Call next-task with your "
                "agent id (for example claude, codex, workbuddy); it returns either one Task "
                "with a lease, or the reason nothing is offered and when to ask again. The "
                "lease token proves you hold the Task: pass it to every later call and never "
                "show it to anyone. Follow the `instructions` returned with the Task: work in "
                "the execution Role it names, call report-progress at the stated interval, "
                "and obey `control` in every answer: continue, pause, wait or stop. Ask a "
                "person with ask-human instead of guessing. Finish with submit-task; it "
                "succeeds only after findings and acceptance evidence are published. If you "
                "cannot continue, call release-task. Do not change the Task's lifecycle "
                "column yourself and do not work on a Task you do not hold."
            ),
            tools=[
                RegisterAgent(), NextTask(), ClaimTask(), ReportProgress(), CheckLease(),
                AskHuman(), SubmitTask(), ReleaseTask(),
            ],
        )


__all__ = ["ClaimRole"]
