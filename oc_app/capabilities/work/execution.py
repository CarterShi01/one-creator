"""Task execution Roles selected from Task DAG membership."""

from contexture import PostProcess, Role

from .publication import RootTaskPublication, TaskPublication
from .tools import (
    AppendTaskNotes, AppendTaskResult, ListTaskContext, ReadTaskContext, WriteTaskResult,
)


class TaskContextRole(Role):
    """The one home of the five Task Context Tools both execution Roles use."""

    def __init__(self) -> None:
        super().__init__(
            name="task-context",
            description="Read one Task's Context and write its notes and results.",
            instructions=(
                "These Tools serve whichever execution Role Work selected for the Task "
                "(task-execution or root-task-execution); follow that Role's instructions for "
                "what to read and publish. list-context and read-context read the Task "
                "Context; append-notes keeps resumable state in notes.md; write-result and "
                "append-result publish findings.md and acceptance.md. brief.md, inherited.md "
                "and spec.md are system-managed and never written here."
            ),
            tools=[ListTaskContext(), ReadTaskContext(), AppendTaskNotes(),
                   WriteTaskResult(), AppendTaskResult()],
        )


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
                "Execute only the Task named by the current lease. Use the "
                "Tools of work/task-context. List the "
                "Task Context first, read brief.md, then inherited.md when present, and load "
                "only other documents needed for this turn. Read selected Project and Team inputs "
                "through work/read-inputs at their "
                "pinned versions. Resolve required omissions before proceeding; do not load an "
                "entire Project by default. spec.md belongs only to a Root "
                "Task. brief.md and inherited.md are system-managed and must not be edited. "
                "Use notes.md for concise resumable state when another turn may need to "
                "continue. Keep Task lifecycle, dependency edits, assignment, and execution "
                "selection in the parent Work Role. Archived Tasks are read-only."
            ),
            post_process=post_process or TaskPublication(),
        )


class RootTaskExecutionRole(TaskExecutionRole):
    def __init__(self) -> None:
        super().__init__(
            name="root-task-execution",
            description="Execute and consolidate the unique Root Task of one affair.",
            instructions=(
                "Execute the unique Root Task selected by Work from the Task DAG, using the "
                "Tools of work/task-context. Start by "
                "listing its Context and reading spec.md for the whole-affair objective, then "
                "read brief.md, inherited.md, and only the additional documents needed now. "
                "Read the selected sources through work/read-inputs; required omissions need "
                "explicit resolution. The Root has stable execution members independently of "
                "external prerequisites. Verify the complete affair against spec and "
                "inspect constituent Task findings by stable refs when aggregation requires "
                "more than the direct inherited handoff. Do not create another plan, Root "
                "record or lifecycle. Use Work's existing explicit membership. Maintain notes.md only for resumable "
                "execution state; the declared Root Publication owns final consolidation."
            ),
            post_process=RootTaskPublication(),
        )


__all__ = ["RootTaskExecutionRole", "TaskContextRole", "TaskExecutionRole"]
