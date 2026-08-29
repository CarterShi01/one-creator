"""Contexture Tool declarations for Execution-owned workflows."""

from typing import Any

from contexture import Tool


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
    "BlockCard", "CancelCard", "CheckRun", "CompleteCard", "ControlBlockCard",
    "ControlCompleteCard", "NextWork", "ObserveCard", "ParsePending", "PendingWork",
    "RenewRun", "ReportWork", "RespondWork", "UnblockCard", "WorkChanges",
]
