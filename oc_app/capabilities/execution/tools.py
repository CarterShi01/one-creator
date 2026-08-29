"""Contexture Tool declarations for Execution-owned workflows."""

from typing import Any

from contexture import Tool


class CreateOrchestration(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="create-orchestration",
            description="Create a WorkExecution-owned developer/reviewer/fixer ordering ledger.",
        )

    async def invoke(
        self, project_ref: str, workitem_ref: str, card_ref: str,
        developer_role_ref: str, reviewer_role_ref: str, fixer_role_ref: str,
        idempotency_key: str, max_fixer_rounds: int = 1,
    ) -> dict:
        return self.channels.execution_api.create_orchestration(
            project_ref=project_ref, workitem_ref=workitem_ref, card_ref=card_ref,
            developer_role_ref=developer_role_ref,
            reviewer_role_ref=reviewer_role_ref, fixer_role_ref=fixer_role_ref,
            idempotency_key=idempotency_key, max_fixer_rounds=max_fixer_rounds,
        )


class OrchestrationGet(Tool):
    def __init__(self) -> None:
        super().__init__(name="orchestration-get", description="Read one WorkExecution ordering ledger.", read_only=True)

    async def invoke(self, orchestration_id: str) -> dict:
        return self.channels.execution_api.orchestration(orchestration_id)


class OrchestrationUsage(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="orchestration-usage",
            description="Aggregate live Hand Session usage for one WorkExecution ledger.",
            read_only=True,
        )

    async def invoke(self, orchestration_id: str) -> dict:
        return self.channels.execution_api.orchestration_usage(orchestration_id)


class Orchestrations(Tool):
    def __init__(self) -> None:
        super().__init__(name="orchestrations", description="List WorkExecution ordering ledgers.", read_only=True)

    async def invoke(self, project_ref: str | None = None,
                     workitem_ref: str | None = None,
                     include_released: bool = False, limit: int = 200) -> dict:
        return self.channels.execution_api.orchestrations(
            project_ref=project_ref, workitem_ref=workitem_ref,
            include_released=include_released, limit=limit,
        )


class AppendOrchestrationStep(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="append-orchestration-step",
            description="CAS-append a content-free Hand result edge to a WorkExecution ledger.",
        )

    async def invoke(
        self, orchestration_id: str, expected_revision: int, step_key: str,
        kind: str, role_ref: str, binding_id: str, outcome: str,
        evidence_sha256: str, parent_step_key: str | None = None,
        attempt: int = 1,
    ) -> dict:
        return self.channels.execution_api.append_orchestration_step(
            orchestration_id, expected_revision=expected_revision,
            step_key=step_key, kind=kind, role_ref=role_ref,
            binding_id=binding_id, outcome=outcome,
            evidence_sha256=evidence_sha256,
            parent_step_key=parent_step_key, attempt=attempt,
        )


class CloseOrchestration(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="close-orchestration",
            description="Close a WorkExecution ledger; WorkItem acceptance requires an independent receipt.",
        )

    async def invoke(self, orchestration_id: str, expected_revision: int,
                     outcome: str, workitem_acceptance_ref: str | None = None) -> dict:
        return self.channels.execution_api.close_orchestration(
            orchestration_id, expected_revision=expected_revision,
            outcome=outcome, workitem_acceptance_ref=workitem_acceptance_ref,
        )


class ParsePending(Tool):
    def __init__(self): super().__init__(name="parse-pending", description="Project Card notes into pending and resolved HITL requests.", read_only=True)
    async def invoke(self, notes: list[dict[str, Any]]) -> dict: return self.channels.execution_api.parse_pending(notes)


class ObserveCard(Tool):
    def __init__(self): super().__init__(name="card-observation", description="Read one scoped Card plus its latest execution event.", read_only=True)
    async def invoke(self, card_id: str, board: str) -> dict: return self.channels.execution_api.card_observation(card_id, board)


class CheckRun(Tool):
    def __init__(self): super().__init__(name="check-run", description="Check whether a scoped Card run remains authoritative.", read_only=True)
    async def invoke(self, card_id: str, run_id: str, board: str) -> dict: return self.channels.execution_api.check_run(card_id, run_id, board)


class RenewRun(Tool):
    def __init__(self): super().__init__(name="renew-run", description="Explicitly renew one scoped Runner Card lease.")
    async def invoke(self, card_id: str, run_id: str, runner_id: str, board: str) -> dict:
        return self.channels.execution_api.renew_run(card_id, run_id, runner_id, board)


class CompleteCard(Tool):
    def __init__(self): super().__init__(name="complete-card", description="Lease-fenced terminal completion of one scoped Card.")
    async def invoke(self, card_id: str, run_id: str, runner_id: str, result: str,
                     *, summary: str | None = None, board: str) -> dict:
        return self.channels.execution_api.complete_card(
            card_id=card_id, run_id=run_id, runner_id=runner_id,
            result=result, summary=summary, board=board)


class BlockCard(Tool):
    def __init__(self): super().__init__(name="block-card", description="Lease-fenced transition of one scoped Card to human-blocked.")
    async def invoke(self, card_id: str, run_id: str, runner_id: str, reason: str, *, board: str,
                     question: str | None = None, options: list | None = None,
                     kind: str | None = None, source: str | None = None,
                     request_id: str | None = None, resume: dict | None = None,
                     tool_call: dict | None = None) -> dict:
        return self.channels.execution_api.block_card(
            card_id=card_id, run_id=run_id, runner_id=runner_id, reason=reason,
            board=board, question=question, options=options, kind=kind, source=source,
            request_id=request_id, resume=resume, tool_call=tool_call)


class ControlCompleteCard(Tool):
    def __init__(self): super().__init__(name="control-complete-card", description="Founder takeover: complete one currently leased Card run.")
    async def invoke(self, card_id: str, run_id: str, result: str, *, board: str,
                     summary: str | None = None) -> dict:
        return self.channels.execution_api.control_complete_card(
            card_id=card_id, run_id=run_id, result=result, board=board, summary=summary)


class ControlBlockCard(Tool):
    def __init__(self): super().__init__(name="control-block-card", description="Founder takeover: block one currently leased Card run.")
    async def invoke(self, card_id: str, run_id: str, reason: str, *, board: str) -> dict:
        return self.channels.execution_api.control_block_card(
            card_id=card_id, run_id=run_id, reason=reason, board=board)


class CancelCard(Tool):
    def __init__(self): super().__init__(name="cancel-card", description="Archive one scoped Card and fence its active run.")
    async def invoke(self, card_id: str, board: str, reason: str | None = None) -> dict:
        return self.channels.execution_api.cancel_card(card_id=card_id, board=board, reason=reason)


class UnblockCard(Tool):
    def __init__(self): super().__init__(name="unblock-card", description="Release one scoped blocked Card for re-execution.")
    async def invoke(self, card_id: str, board: str, reason: str | None = None) -> dict:
        return self.channels.execution_api.unblock_card(card_id=card_id, board=board, reason=reason)


class NextWork(Tool):
    def __init__(self): super().__init__(name="next-work", description="List and atomically claim the next ready Cards in caller-scoped WorkItems.")
    async def invoke(self, project: str | None = None, board: str | None = None,
                     executor: str | None = None, automated: bool = False,
                     limit: int = 1, runner_id: str | None = None,
                     hand_ref: str | None = None, runtime_host_ref: str | None = None,
                     claim: bool = True) -> dict:
        return self.channels.execution_api.next_work(
            project=project, board=board, executor=executor, automated=automated,
            limit=limit, runner_id=runner_id, hand_ref=hand_ref,
            runtime_host_ref=runtime_host_ref, claim=claim)


class PendingWork(Tool):
    def __init__(self): super().__init__(name="pending-work", description="Read unresolved HITL requests from caller-scoped blocked Cards.", read_only=True)
    async def invoke(self, project: str | None = None, board: str | None = None,
                     limit: int = 50) -> dict:
        return self.channels.execution_api.pending_work(project=project, board=board, limit=limit)


class RespondWork(Tool):
    def __init__(self): super().__init__(name="respond-work", description="Durably answer a pending HITL request, then release its Card.")
    async def invoke(self, card_id: str, request_id: str, board: str,
                     option_id: str | None = None, text: str | None = None) -> dict:
        return self.channels.execution_api.respond_work(
            card_id=card_id, request_id=request_id, board=board,
            option_id=option_id, text=text)


class WorkChanges(Tool):
    def __init__(self): super().__init__(name="work-changes", description="Read the append-only execution event cursor for one scoped board.", read_only=True)
    async def invoke(self, board: str, since_event_id: int = 0, limit: int = 200,
                     kinds: list[str] | None = None) -> dict:
        return self.channels.execution_api.work_changes(
            board=board, since_event_id=since_event_id, limit=limit, kinds=kinds)


class ReportWork(Tool):
    def __init__(self): super().__init__(name="report-work", description="Append a scoped execution discovery/report event without changing Card state.")
    async def invoke(self, card_id: str, kind: str, board: str, *,
                     need: str | None = None, body: str | None = None,
                     crosses: list[str] | None = None, suggest_role: str | None = None,
                     target_project: str | None = None, run_id: str | None = None) -> dict:
        return self.channels.execution_api.report_work(
            card_id=card_id, kind=kind, board=board, need=need, body=body,
            crosses=crosses, suggest_role=suggest_role,
            target_project=target_project, run_id=run_id)


__all__ = [
    "AppendOrchestrationStep", "BlockCard", "CancelCard", "CheckRun",
    "CloseOrchestration", "CompleteCard", "ControlBlockCard",
    "ControlCompleteCard", "CreateOrchestration", "NextWork", "ObserveCard",
    "OrchestrationGet", "OrchestrationUsage", "Orchestrations", "ParsePending",
    "PendingWork", "RenewRun", "ReportWork", "RespondWork", "UnblockCard",
    "WorkChanges",
]
