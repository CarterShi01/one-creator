"""Compile authoritative WorkItem policy into a provider-neutral grant."""

from copy import deepcopy

from ..domain import ExecutionGrant


class ExecutionGrantCompiler:
    def compile(
        self, workitem: dict, *, project_ref: str, workitem_ref: str,
        card_ref: str, role_ref: str, executor_kind: str,
        machine_ref: str, machine_platform: str,
    ) -> ExecutionGrant:
        if (workitem.get("ref") != workitem_ref
                or workitem.get("project_ref") != project_ref
                or workitem.get("status") != "active"):
            raise ValueError("ExecutionGrant requires the active authoritative WorkItem")
        runtime = workitem.get("runtime") if isinstance(workitem.get("runtime"), dict) else {}
        board = str(runtime.get("board_ref") or "").removeprefix("kanban://")
        card_board, separator, card_id = card_ref.removeprefix("card://").rpartition("/")
        if not separator or not card_id or card_board != board:
            raise ValueError("ExecutionGrant Card does not belong to the WorkItem board")
        execution = (
            workitem.get("execution_policy")
            if isinstance(workitem.get("execution_policy"), dict) else {}
        )
        allowed_roles = set(execution.get("allowed_role_refs") or ())
        if allowed_roles and role_ref not in allowed_roles:
            raise PermissionError("ExecutionGrant Role is outside WorkItem policy")
        allowed_executors = set(execution.get("allowed_executor_kinds") or ())
        if allowed_executors and executor_kind not in allowed_executors:
            raise PermissionError("ExecutionGrant executor is outside WorkItem policy")
        return ExecutionGrant(
            project_ref=project_ref, workitem_ref=workitem_ref, card_ref=card_ref,
            role_ref=role_ref, executor_kind=executor_kind,
            machine_ref=machine_ref, machine_platform=machine_platform,
            tool_policy=deepcopy(execution.get("tool_policy")),
        )


__all__ = ["ExecutionGrantCompiler"]
