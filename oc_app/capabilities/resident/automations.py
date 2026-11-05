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


class ValidateAutomation(Tool):
    def __init__(self) -> None:
        super().__init__(name="validate", description="Validate and normalize a complete Automation Definition proposal without writing.", read_only=True)

    async def invoke(self, proposal: dict) -> dict:
        return await services(self).resident_api.validate_automation(proposal)


class CreateAutomation(Tool):
    def __init__(self) -> None:
        super().__init__(name="create", description="Create one validated unattended Automation Definition through a selected Provider.")

    async def invoke(self, name: str, instruction: str, trigger: dict,
                     context_refs: list[str], output_policy: dict,
                     provider_ref: str, idempotency_key: str) -> dict:
        return await services(self).resident_api.create_automation({
            "name": name, "instruction": instruction, "trigger": trigger,
            "context_refs": context_refs, "output_policy": output_policy,
            "provider_ref": provider_ref, "idempotency_key": idempotency_key,
        })


class UpdateAutomation(Tool):
    def __init__(self) -> None:
        super().__init__(name="update", description="Apply a revision-guarded patch to one Automation Definition.")

    async def invoke(self, automation_ref: str, patch: dict, expected_revision: str,
                     idempotency_key: str) -> dict:
        return await services(self).resident_api.update_automation(
            automation_ref, patch, expected_revision, idempotency_key,
        )


class PauseAutomation(Tool):
    def __init__(self) -> None:
        super().__init__(name="pause", description="Pause future triggers for one Automation Definition without stopping an active Run.")

    async def invoke(self, automation_ref: str, expected_revision: str,
                     idempotency_key: str, reason: str = "") -> dict:
        return await services(self).resident_api.pause_automation(
            automation_ref, reason, expected_revision, idempotency_key,
        )


class ResumeAutomation(Tool):
    def __init__(self) -> None:
        super().__init__(name="resume", description="Resume future triggers for one paused Automation Definition after validation.")

    async def invoke(self, automation_ref: str, expected_revision: str,
                     idempotency_key: str) -> dict:
        return await services(self).resident_api.resume_automation(
            automation_ref, expected_revision, idempotency_key,
        )


class DeleteAutomation(Tool):
    def __init__(self) -> None:
        super().__init__(name="delete", description="Delete one Automation Definition while retaining provider-supported Run history.")

    async def invoke(self, automation_ref: str, expected_revision: str,
                     idempotency_key: str) -> dict:
        return await services(self).resident_api.delete_automation(
            automation_ref, expected_revision, idempotency_key,
        )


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


class AuthorAutomation(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="author-automation",
            description="Turn an unattended-work request into a valid provider-bound Definition.",
            instructions=(
                "1. Inspect candidate Providers and select only one with fresh evidence for every "
                "required capability. 2. Write a self-contained instruction, but keep changing OC "
                "facts as context_refs. 3. Make trigger timezone, output policy, and failure attention "
                "explicit. 4. Validate the complete proposal. 5. Show the material behavior and obtain "
                "confirmation before create. 6. Create once with an idempotency key and re-read the "
                "returned automation_ref. Never test authoring by creating a disposable live schedule."
            ),
            uses=(
                "resident/providers/list", "resident/providers/get",
                "resident/automations/definitions/validate",
                "resident/automations/definitions/create",
                "resident/automations/definitions/get",
            ),
        )


class ChangeAutomation(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="change-automation",
            description="Safely change, pause, resume, or delete an existing Automation Definition.",
            instructions=(
                "1. Get the exact Definition and current revision. 2. Preserve fields the user did not "
                "ask to change and validate the complete resulting Definition. 3. Explain changes to "
                "trigger, instruction, context, output, Provider, or enabled state. 4. Obtain clear "
                "confirmation for delete or material behavioral changes. 5. Send one idempotent write "
                "with the expected revision. 6. Re-read the Definition and report convergence; a receipt "
                "alone is not convergence."
            ),
            uses=(
                "resident/automations/definitions/get",
                "resident/automations/definitions/validate",
                "resident/automations/definitions/update",
                "resident/automations/definitions/pause",
                "resident/automations/definitions/resume",
                "resident/automations/definitions/delete",
            ),
        )


class AutomationDefinitionsRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="definitions",
            description="Read and change unattended work intent, triggers, context, and output policy.",
            instructions=(
                "List without instruction bodies, then get the exact automation_ref before a change. "
                "Validate the complete proposed Definition against the selected Provider before create "
                "or update. Preserve context_refs as OC refs instead of copying mutable OC data into "
                "the instruction. Check supported_actions and freshness, use the current revision when "
                "provided, obtain clear confirmation for delete or material schedule/output changes, "
                "and re-read after every receipt."
            ),
            skills=[AuthorAutomation(), ChangeAutomation()],
            tools=[
                ListAutomations(), GetAutomation(), ValidateAutomation(), CreateAutomation(),
                UpdateAutomation(), PauseAutomation(), ResumeAutomation(), DeleteAutomation(),
                ReportAutomationDefinition(),
            ],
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


class StartAutomationRun(Tool):
    def __init__(self) -> None:
        super().__init__(name="start", description="Start one new Run of an existing enabled Automation Definition.")

    async def invoke(self, automation_ref: str, idempotency_key: str,
                     reason: str = "") -> dict:
        return await services(self).resident_api.start_run(
            automation_ref, idempotency_key=idempotency_key, reason=reason,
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


class RecoverAutomationRun(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="recover-automation-run",
            description="Diagnose a failed, missing, stale, or blocked Automation Run.",
            instructions=(
                "1. Get the Definition and Provider evidence. 2. List Runs and select the exact run_ref. "
                "3. Read bounded output only when metadata is insufficient. 4. Classify definition error, "
                "provider outage, connection failure, authorization need, or unknown; do not rewrite intent "
                "to hide an outage. 5. If the Definition remains valid and the user approves, start one new "
                "Run with an idempotency key. 6. Re-read the new Run and report what remains unproven."
            ),
            uses=(
                "resident/automations/definitions/get", "resident/providers/get",
                "resident/automations/runs/list", "resident/automations/runs/get",
                "resident/automations/runs/get-output", "resident/automations/runs/start",
            ),
        )


class AutomationRunsRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="runs",
            description="Start and diagnose concrete executions of Resident Automation Definitions.",
            instructions=(
                "Start only an existing Definition named by automation_ref. List bounded Run metadata "
                "before reading an output body. Diagnose from the Definition, Provider evidence, and Run "
                "record together; never infer business completion from provider success alone. A retry is "
                "a new Run, not a mutation of history. Re-read after start and preserve unknown when the "
                "Provider cannot prove a terminal state."
            ),
            skills=[RecoverAutomationRun()],
            tools=[
                ListAutomationRuns(), GetAutomationRun(), GetAutomationRunOutput(),
                StartAutomationRun(), ReportAutomationRun(),
            ],
        )


class AutomationsRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="automations",
            description="Manage unattended work definitions and inspect their provider executions.",
            instructions=(
                "Open definitions to inspect or change what should run, its trigger, context, and "
                "output policy. Open runs to start or diagnose a concrete execution. A Definition "
                "is not a Run, and a Resident Run is not a Work Task Attempt. Provider outage must "
                "not be repaired by silently changing user intent or deleting the Definition."
            ),
            children=[AutomationDefinitionsRole(), AutomationRunsRole()],
        )


__all__ = ["AutomationsRole"]
