"""Task execution Roles selected from Kanboard DAG membership."""

from contexture import PostProcess, Role

from .publication import RootTaskPublication, TaskPublication
from .tools import AppendTaskNotes, ListTaskContext, ReadTaskContext


class TaskExecutionRole(Role):
    def __init__(
        self, *, name: str = "task-execution",
        description: str = "Execute one ordinary Task from its managed inputs.",
        instructions: str | None = None,
        post_process: PostProcess | None = None,
    ) -> None:
        super().__init__(
            name=name,
            description=description,
            instructions=instructions or (
                "Execute only the Task and workspace named by the current Session. List the "
                "Task Context first, read brief.md, then inherited.md when present, and load "
                "only other documents needed for this turn. spec.md belongs only to a Root "
                "Task. brief.md and inherited.md are system-managed and must not be edited. "
                "Use notes.md for concise resumable state when another turn may need to "
                "continue. Keep Task lifecycle, dependency edits, assignment, and execution "
                "selection in the parent Work Role. Archived Tasks are read-only."
            ),
            tools=[ListTaskContext(), ReadTaskContext(), AppendTaskNotes()],
            post_process=post_process or TaskPublication(),
        )


class RootTaskExecutionRole(TaskExecutionRole):
    def __init__(self) -> None:
        super().__init__(
            name="root-task-execution",
            description="Execute and consolidate the unique Root Task of one affair.",
            instructions=(
                "Execute the unique Root Task selected by Work from the Kanboard DAG. Start by "
                "listing its Context and reading spec.md for the whole-affair objective, then "
                "read brief.md, inherited.md, and only the additional documents needed now. "
                "The Root is the final sink, so verify the complete affair against spec and "
                "inspect constituent Task findings by stable refs when aggregation requires "
                "more than the direct inherited handoff. Do not create another plan, Root "
                "record, membership table, or lifecycle. Maintain notes.md only for resumable "
                "execution state; the declared Root Publication owns final consolidation."
            ),
            post_process=RootTaskPublication(),
        )


__all__ = ["RootTaskExecutionRole", "TaskExecutionRole"]
