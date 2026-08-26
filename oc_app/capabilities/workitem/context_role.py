"""WorkItem's Work-Unit-backed progressive-disclosure Context Role."""

from oc_app.capabilities.context import ContextRole


class WorkItemContextRole(ContextRole):
    def __init__(self) -> None:
        super().__init__(
            channel="workitem_api",
            description="Exchange execution context, reports, outputs, and evidence in one Work Unit.",
            instructions=(
                "Use the Work Unit for execution handoff and evidence. List first, then read only "
                "documents needed by the current Card. Keep WorkItem contract, ledger, status, and "
                "runtime binding in the parent Role. Accepted or canceled WorkItems are read-only."
            ),
        )


__all__ = ["WorkItemContextRole"]
