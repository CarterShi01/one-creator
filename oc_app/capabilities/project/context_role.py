"""Project's multi-genre progressive-disclosure Context Role."""

from oc_app.capabilities.context import ContextRole


class ProjectContextRole(ContextRole):
    def __init__(self) -> None:
        super().__init__(
            channel="project_api",
            description="Maintain a Project's genres, memory, notes, and resources.",
            instructions=(
                "List metadata before reading bodies. Route formal documents to product, design, "
                "adr, research, runbook, or reference; short durable conclusions to memory; "
                "working material to notes; external material to resources. Only promote WorkItem "
                "findings that remain useful after that execution. Archived Projects are read-only."
            ),
        )


__all__ = ["ProjectContextRole"]
