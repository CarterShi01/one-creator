"""Contexture projection of provider-neutral Resident automations."""

from contexture import Role, Skill, Tool
from typing import Annotated
from pydantic import Field, StrictInt

from oc_app.capabilities.access import services


class ListAutomations(Tool):
    def __init__(self) -> None:
        super().__init__(name="list", description="List visible Automation Definitions without instruction bodies.", read_only=True)

    async def invoke(self, state: str = "", provider_ref: str = "", limit: int = 100,
                     cursor: str | None = None) -> dict:
        return await services(self).resident_api.list_automations(
            state=state, provider_ref=provider_ref, limit=limit, cursor=cursor,
        )


class GetAutomation(Tool):
    def __init__(self) -> None:
        super().__init__(name="get", description="Read one Automation Definition, provider binding, revision, and supported actions.", read_only=True)

    async def invoke(self, automation_ref: str) -> dict:
        return await services(self).resident_api.get_automation(automation_ref)


class ReportAutomationDefinition(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="report",
            description="Report one bounded Automation Definition snapshot owned by this Provider principal.",
        )

    async def invoke(self, provider_ref: str, automation_ref: str, generation: Annotated[StrictInt, Field(gt=0)],
                     observed_at: str, definition: dict, evidence_digest: str,
                     idempotency_key: str) -> dict:
        return await services(self).resident_api.report_automation_definition(
            provider_ref, automation_ref, generation, observed_at, definition,
            evidence_digest, idempotency_key,
        )


class RecordAutomation(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="record-automation",
            description="Keep OC's record of an automation you run on your own platform current.",
            instructions=(
                "1. Create, change, pause, or delete the scheduled task on your own platform; OC never "
                "does this for you. 2. Report its current Definition with the next generation number, "
                "including its schedule as you declared it and what it does. 3. Re-read the record and "
                "confirm it matches what your platform now holds."
            ),
            uses=(
                "resident/automations/definitions/report",
                "resident/automations/definitions/get",
            ),
        )


class AutomationDefinitionsRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="definitions",
            description="Read and report the automations Agents run on their own platforms.",
            instructions=(
                "These are records. The Agent that owns an automation creates, changes, and runs it "
                "on its own platform and reports its current Definition here; OC never creates, "
                "changes, pauses, or triggers it. List without instruction bodies, then get one "
                "automation_ref for detail."
            ),
            skills=[RecordAutomation()],
            tools=[ListAutomations(), GetAutomation(), ReportAutomationDefinition()],
        )


class ListAutomationRuns(Tool):
    def __init__(self) -> None:
        super().__init__(name="list", description="List bounded Run metadata for one Automation Definition without output bodies.", read_only=True)

    async def invoke(self, automation_ref: str, state: str = "", limit: int = 50,
                     cursor: str | None = None) -> dict:
        return await services(self).resident_api.list_runs(
            automation_ref, state=state, limit=limit, cursor=cursor,
        )


class GetAutomationRun(Tool):
    def __init__(self) -> None:
        super().__init__(name="get", description="Read one Automation Run state, evidence, usage, and output descriptors.", read_only=True)

    async def invoke(self, run_ref: str) -> dict:
        return await services(self).resident_api.get_run(run_ref)


class GetAutomationRunOutput(Tool):
    def __init__(self) -> None:
        super().__init__(name="get-output", description="Read one bounded Automation Run output selected by opaque output_ref.", read_only=True)

    async def invoke(self, run_ref: str, output_ref: str = "", byte_budget: int = 262_144) -> dict:
        return await services(self).resident_api.get_run_output(
            run_ref, output_ref=output_ref, byte_budget=byte_budget,
        )


class ReportAutomationRun(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="report",
            description="Report one bounded state transition for an Automation Run owned by this Provider principal.",
        )

    async def invoke(self, provider_ref: str, automation_ref: str, run_ref: str,
                     sequence: Annotated[StrictInt, Field(gt=0)], observed_at: str, state: str, summary: str,
                     result_refs: list[str], evidence_digest: str, usage: dict,
                     idempotency_key: str) -> dict:
        return await services(self).resident_api.report_run_transition(
            provider_ref, automation_ref, run_ref, sequence, observed_at, state,
            summary, result_refs, evidence_digest, usage, idempotency_key,
        )


class AutomationRunsRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="runs",
            description="Read and report the runs of automations Agents run themselves.",
            instructions=(
                "The owning Agent reports each Run state transition. List bounded Run metadata "
                "before reading an output body; never infer business completion from provider "
                "success alone, and keep unknown when the Agent has not reported a terminal state. "
                "OC cannot start or retry a Run."
            ),
            tools=[
                ListAutomationRuns(), GetAutomationRun(), GetAutomationRunOutput(),
                ReportAutomationRun(),
            ],
        )


class AutomationsRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="automations",
            description="Records of automations that Agents run on their own platforms.",
            instructions=(
                "Automation does not belong to OC: Agents run their own scheduled tasks and report "
                "them here, and OC only keeps the record. Open definitions for what an automation "
                "does and its declared schedule; open runs for what it reported. A Definition is "
                "not a Run, and a Run is not a Work Task."
            ),
            children=[AutomationDefinitionsRole(), AutomationRunsRole()],
        )


__all__ = ["AutomationsRole"]
