"""MCP binding for A2A Task core operations and the OC executor extension."""

import sqlite3
from typing import Any, Dict, List, Optional

from task_errors import TaskError, TaskNotFound
import task_runtime


_TASK_CORE_KEYS = {"id", "contextId", "status", "artifacts", "history", "metadata"}
_TASK_META_KEYS = {"revision", "createdAt", "updatedAt", "terminalAt"}


def _error(error):
    message = "Task not found" if isinstance(error, TaskNotFound) else str(error)
    return {"ok": False, "error": {"code": error.code, "message": message}}


def _success(**payload):
    return {"ok": True, **payload}


def _task_wire(task):
    return {key: value for key, value in task.items() if key in _TASK_CORE_KEYS}


def _task_meta(task):
    return {key: task[key] for key in _TASK_META_KEYS if key in task}


def _operation_result(result):
    value = dict(result)
    task = value.get("task")
    if isinstance(task, dict) and "id" in task:
        value["task"] = _task_wire(task)
        for key, item in _task_meta(task).items():
            value.setdefault(key, item)
    return value


def register(mcp, *, io, principal, role, runtime=None, tools=None):
    runtime_instance = runtime
    allowed = set(tools or {
        "task_send", "task_get", "task_list", "task_cancel",
        "task_claim", "task_report", "task_artifact", "task_complete",
    })

    def expose(name):
        return mcp.tool() if name in allowed else (lambda fn: fn)

    def resolve_runtime():
        nonlocal runtime_instance
        if runtime_instance is None:
            runtime_instance = task_runtime.TaskRuntime.from_identity(principal, role)
        return runtime_instance

    async def invoke(method_name, *args, **kwargs):
        try:
            method = getattr(resolve_runtime(), method_name)
        except Exception:  # noqa: BLE001 -- cross-domain authority availability is isolated here
            return {"ok": False, "error": {
                "code": "task-runtime-unavailable", "message": "Task runtime is unavailable"}}
        try:
            return await io(method, *args, **kwargs)
        except TaskError as error:
            return _error(error)
        except sqlite3.Error:
            return {"ok": False, "error": {
                "code": "task-store-unavailable", "message": "Task Store is unavailable"}}

    @expose("task_send")
    async def task_send(message: Dict[str, Any], request_extension: Dict[str, Any],
                        task_extension: Optional[Dict[str, Any]] = None,
                        context_id: Optional[str] = None,
                        reference_task_ids: Optional[List[str]] = None) -> Dict[str, Any]:
        """Send an A2A Message. Product-facing WorkItem creation uses tracking=required
        and one strictly validated task_extension; this creates one Brain-owned A2A Task.
        tracking=auto may return an untracked Message. Task IDs are server-generated."""
        result = await invoke(
            "send", message, request_extension, task_extension,
            context_id, reference_task_ids)
        return result if result.get("ok") is False else _success(**_operation_result(result))

    @expose("task_get")
    async def task_get(task_id: str, history_length: int = 0,
                       include_artifacts: bool = False) -> Dict[str, Any]:
        """Get one scoped Brain-owned Task. Unauthorized and absent IDs are both not-found."""
        result = await invoke("get", task_id, history_length, include_artifacts)
        if result.get("ok") is False:
            return result
        return _success(task=_task_wire(result), **_task_meta(result))

    @expose("task_list")
    async def task_list(context_id: Optional[str] = None, state: Optional[str] = None,
                        page_size: int = 50, page_token: Optional[str] = None,
                        updated_after: Optional[str] = None) -> Dict[str, Any]:
        """List scoped Tasks newest first with opaque cursor pagination."""
        result = await invoke(
            "list", context_id, state, page_size, page_token, updated_after)
        if result.get("ok") is False:
            return result
        tasks = result.get("tasks") or []
        task_meta = {task["id"]: _task_meta(task) for task in tasks}
        return _success(
            tasks=[_task_wire(task) for task in tasks],
            taskMeta=task_meta,
            nextPageToken=result.get("nextPageToken") or "",
            pageSize=result.get("pageSize"),
            totalSize=result.get("totalSize"),
        )

    @expose("task_cancel")
    async def task_cancel(task_id: str, reason: Optional[str] = None,
                          expected_revision: Optional[int] = None) -> Dict[str, Any]:
        """Cancel a non-terminal Task and atomically close its active attempt."""
        result = await invoke("cancel", task_id, reason, expected_revision)
        return result if result.get("ok") is False else _success(**_operation_result(result))

    @expose("task_claim")
    async def task_claim(task_id: str, hand_ref: str, expected_revision: int) -> Dict[str, Any]:
        """Claim the assigned Task on a concrete Hand instance and receive an attempt lease."""
        result = await invoke("claim", task_id, hand_ref, expected_revision)
        return result if result.get("ok") is False else _success(**_operation_result(result))

    @expose("task_report")
    async def task_report(task_id: str, attempt_id: str, lease_token: str,
                          expected_revision: int, expected_attempt_revision: int,
                          state: Optional[str] = None,
                          message: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Heartbeat an attempt when message is absent, or report an interrupted/working status."""
        result = await invoke(
            "report", task_id, attempt_id, lease_token, expected_revision,
            expected_attempt_revision, state, message)
        return result if result.get("ok") is False else _success(**_operation_result(result))

    @expose("task_artifact")
    async def task_artifact(task_id: str, attempt_id: str, lease_token: str,
                            expected_revision: int, expected_attempt_revision: int,
                            artifact: Dict[str, Any]) -> Dict[str, Any]:
        """Attach a ref/URL-based A2A Artifact under Task and attempt CAS guards."""
        result = await invoke(
            "artifact", task_id, attempt_id, lease_token,
            expected_revision, expected_attempt_revision, artifact)
        return result if result.get("ok") is False else _success(**_operation_result(result))

    @expose("task_complete")
    async def task_complete(task_id: str, attempt_id: str, lease_token: str,
                            expected_revision: int, expected_attempt_revision: int,
                            state: str = "TASK_STATE_COMPLETED",
                            text: Optional[str] = None) -> Dict[str, Any]:
        """Complete or fail the active attempt. Terminal Tasks never restart."""
        result = await invoke(
            "complete", task_id, attempt_id, lease_token,
            expected_revision, expected_attempt_revision, state, text)
        return result if result.get("ok") is False else _success(**_operation_result(result))
