"""Account-surface tools for Platform Operations; not another business module."""

from contexture import Tool

from oc_app.capabilities.access import services
from oc_app.capabilities.change_operation_results import committed_owner_result


def _api(tool):
    return services(tool).operations_api


class BeginChangeOperation(Tool):
    def __init__(self):
        super().__init__(
            name="begin-change-operation",
            description="Begin one explicit user intent. Keep the returned id across calls, not across unrelated goals. "
                        "Scope is a list of space paths such as projects/demo. This creates a factual report, not approval.",
        )

    async def invoke(self, intent: str, scope: list[str], source: str = "mcp",
                     parent_ref: str | None = None) -> dict:
        return {"operation": _api(self).begin(intent, scope, source=source, parent_ref=parent_ref)}


class ApplyChangeOperation(Tool):
    def __init__(self):
        super().__init__(
            name="apply-change-operation",
            description="Make one real, authorized Project write/upload/append/mkdir/move/trash inside an Operation. "
                        "Pass an explicit operation_id and a unique mutation_key. Retry only the identical request/key; "
                        "different bytes require a new key and fresh expected_etag. Never silently retry an interrupted call. "
                        "Project paths are relative (resources/a.md); expected_etag is the owner's bare SHA-256. "
                        "Move/trash are owner/CAS-controlled inside notes or resources; trash preserves file content "
                        "versions for authorized restore, never arbitrary-path or permanent deletion.",
        )

    @committed_owner_result
    async def invoke(self, operation_id: str, mutation_key: str, action: str, project: str,
                     path: str, body: str = "", expected_etag: str | None = None,
                     target: str = "", encoding: str = "utf-8", title: str = "") -> dict:
        return _api(self).apply(
            operation_id, mutation_key, action, project, path, body=body,
            expected_etag=expected_etag, target=target, encoding=encoding, title=title,
        )


class FinishChangeOperation(Tool):
    def __init__(self):
        super().__init__(
            name="finish-change-operation",
            description="Finish the explicit intent as completed, failed or interrupted. Already committed changes "
                        "are never rolled back or hidden; failed steps make the report partial/failed.",
        )

    @committed_owner_result
    async def invoke(self, operation_id: str, outcome: str = "completed", error: str = "") -> dict:
        return {"operation": _api(self).finish(operation_id, outcome=outcome, error=error)}


class ResumeChangeOperation(Tool):
    def __init__(self):
        super().__init__(
            name="resume-change-operation",
            description="Explicitly resume a timed-out intent using its original credential. Uncertain commit evidence "
                        "is refused; inspect the report and begin a new intent rather than blindly repeating side effects.",
        )

    async def invoke(self, operation_id: str) -> dict:
        return {"operation": _api(self).resume(operation_id)}


class ListChangeOperations(Tool):
    def __init__(self):
        super().__init__(name="list-change-operations", read_only=True,
                         description="Read authorized durable change reports, newest first. Old history is not relabeled as Operations.")

    async def invoke(self, path: str = "", limit: int = 50, cursor: str | None = None) -> dict:
        return _api(self).operations(path, limit=limit, cursor=cursor)


class ChangeOperationsIndex(Tool):
    def __init__(self):
        super().__init__(
            name="change-operations-index", read_only=True,
            description="Read the first 50 authorized intent-level reports for the stable Resource index. "
                        "Use list-change-operations for filtering and cursor pagination.",
        )

    async def invoke(self) -> dict:
        return _api(self).operations(limit=50)


class ReadChangeOperation(Tool):
    def __init__(self):
        super().__init__(name="read-change-operation", read_only=True,
                         description="Read one authorized Operation with exact mutation evidence, resource deltas, errors and interruption state.")

    async def invoke(self, operation_id: str) -> dict:
        return {"operation": _api(self).operation(operation_id)}


class DiffChangeOperation(Tool):
    def __init__(self):
        super().__init__(name="diff-change-operation", read_only=True,
                         description="Read an authorized immutable resource diff. Interleaved writers produce separate "
                                     "segments, not a falsely attributed first-to-last diff. segment paginates large Operations.")

    async def invoke(self, operation_id: str, delta_id: str, segment: int = 0) -> dict:
        return _api(self).diff(operation_id, delta_id, segment=segment)


def operation_tools() -> list[Tool]:
    return [BeginChangeOperation(), ApplyChangeOperation(), FinishChangeOperation(),
            ResumeChangeOperation(), ListChangeOperations(), ReadChangeOperation(), DiffChangeOperation(),
            ChangeOperationsIndex()]


__all__ = ["operation_tools"]
