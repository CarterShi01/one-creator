"""Task's storage-backed progressive-disclosure Context Role."""

from oc_app.capabilities.context import ContextRole


class TaskContextRole(ContextRole):
    def __init__(self) -> None:
        super().__init__(
            channel="work_api",
            description="Maintain one Task's private execution context and durable handoffs.",
            instructions=(
                "List metadata before reading bodies, then read only documents needed for the "
                "current work. Keep Task lifecycle, dependency DAG, assignment, and execution "
                "selection in the parent Role. Archived Tasks are read-only."
            ),
        )


__all__ = ["TaskContextRole"]
