"""Agent-facing Tools for holding one Task under an exclusive lease."""

from __future__ import annotations

from contexture import Role, Tool

from oc_app.capabilities.access import services
from oc_app.capabilities.change_operation_results import committed_owner_result
from contexture.usage import Subjects


class RegisterAgent(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="register-agent",
            description="Declare this Agent's kind and the Projects it serves, so its person sees it by name.",
        )

    async def invoke(self, agent: str, wake: str = "human",
                     projects: list[str] | None = None,
                     machine: str | None = None, machine_label: str | None = None,
                     capacity: int | None = None, version: str | None = None) -> dict:
        # ``wake`` is ``hosted`` only for a hosting computer, which also names its machine.
        return services(self).work_lease_api.register_agent(
            agent, wake, projects=projects, machine=machine, machine_label=machine_label,
            capacity=capacity, version=version,
        )


class NextTask(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="next-task",
            description="Claim the next automatic Task this Agent may run, or learn why none is offered.",
        )

    @committed_owner_result
    async def invoke(self, agent: str, project: str | None = None,
                     machine: str | None = None, slot: int | None = None) -> dict:
        automation = services(self).automation_api
        if machine:
            # The person's due schedules are settled when a hosting computer asks.
            automation.settle_schedules("hosting")
        answer = services(self).work_lease_api.next_task(
            agent, project, machine=machine, slot=slot,
        )
        if machine and isinstance(answer, dict):
            # The computer keeps the time and asks again when the next one falls due.
            answer = {**answer, "next_due_at": automation.next_schedule_due()}
        return answer


class ClaimTask(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="claim-task",
            description="Claim one named ready Task, automatic or manual.",
        )

    @committed_owner_result
    async def invoke(self, task_id: str, agent: str, project: str | None = None) -> dict:
        return services(self).work_lease_api.claim_task(task_id, agent, project=project)


class ReportProgress(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="report-progress",
            description=(
                "Report one sentence of progress, extend the lease and receive the current instruction. "
                "Pass control_revision after receiving that direction. Before an atomic long step, "
                "expected_silence_seconds reserves a bounded no-callback window."
            ),
        )

    async def invoke(self, lease: str, summary: str, percent: int | None = None,
                     control_revision: int | None = None,
                     expected_silence_seconds: int | None = None,
                     session: dict | None = None) -> dict:
        return services(self).work_lease_api.report_progress(
            lease, summary, percent=percent, control_revision=control_revision,
            expected_silence_seconds=expected_silence_seconds, session=session,
        )


class CheckLease(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="check-lease",
            description=(
                "Read the held Task's current instruction and keep the lease alive, without a progress entry. "
                "Pass the received control revision on the next call to acknowledge it."
            ),
        )

    async def invoke(self, lease: str, control_revision: int | None = None,
                     session: dict | None = None) -> dict:
        return services(self).work_lease_api.check_lease(
            lease, control_revision=control_revision, session=session,
        )


class AskHuman(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="ask-human",
            description="Ask the person a question or for approval and wait for the answer.",
        )

    async def invoke(self, lease: str, question: str,
                     options: list[str] | None = None, kind: str = "question",
                     tool: dict | None = None) -> dict:
        # ``kind="permission"`` is a hosting computer relaying an Agent's request to
        # run a tool; ``tool`` names its kind and title, and ``options`` are
        # allow_once / allow_always / reject.
        return services(self).work_lease_api.ask_human(lease, question, options=options,
                                                       kind=kind, tool=tool)


class SubmitTask(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="submit-task",
            description=(
                "Close the held Task attempt after publishing findings and an exact PASS, "
                "PARTIAL or BLOCKED acceptance conclusion."
            ),
        )

    @committed_owner_result
    async def invoke(self, lease: str, summary: str = "", outcome: str = "succeeded") -> dict:
        return services(self).work_lease_api.submit_task(lease, summary, outcome=outcome)


class ReleaseTask(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="release-task",
            description="Give the held Task back with a reason; blocked keeps it off the queue.",
        )

    @committed_owner_result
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
                "person with ask-human instead of guessing. Finish with submit-task and the "
                "truthful succeeded, partial or blocked outcome after findings and matching "
                "acceptance evidence are published. Use release-task only when an evidenced "
                "result cannot be formed. Do not change the Task's lifecycle "
                "column yourself and do not work on a Task you do not hold."
            ),
            tools=[
                RegisterAgent(), NextTask(), ClaimTask(), ReportProgress(), CheckLease(),
                AskHuman(), SubmitTask(), ReleaseTask(),
            ],
        )

# Which business objects each call touches, for the usage ledger (Contexture ADR 026).
_TASK = Subjects.template("work://task/{task_id}")
ClaimTask.subjects = _TASK


__all__ = ["ClaimRole"]
