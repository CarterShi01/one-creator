"""Small agent-facing surface over Kanboard-authoritative Project work."""

from contexture import Role, Tool

from .context_role import TaskContextRole


class ListTasks(Tool):
    def __init__(self) -> None:
        super().__init__(name="list-tasks", description="List Tasks on one Project board.", read_only=True)

    async def invoke(self, project: str, include_archived: bool = False, limit: int = 500) -> dict:
        return self.channels.work_api.list_tasks(
            project, include_archived=include_archived, limit=limit
        )


class GetTask(Tool):
    def __init__(self) -> None:
        super().__init__(name="get-task", description="Read one Kanboard-authoritative Task.", read_only=True)

    async def invoke(self, project: str, task_id: str) -> dict:
        return self.channels.work_api.get_task(project, task_id)


class ReadyTasks(Tool):
    def __init__(self) -> None:
        super().__init__(name="ready-tasks", description="List Tasks whose dependencies are complete.", read_only=True)

    async def invoke(self, project: str, limit: int = 200) -> dict:
        return self.channels.work_api.ready_tasks(project, limit=limit)


class TaskGraph(Tool):
    def __init__(self) -> None:
        super().__init__(name="task-graph", description="Read the Project DAG or one connected Task subgraph.", read_only=True)

    async def invoke(self, project: str, task_id: str | None = None, limit: int = 1000) -> dict:
        return self.channels.work_api.task_graph(project, task_id=task_id, limit=limit)


class CreateTask(Tool):
    def __init__(self) -> None:
        super().__init__(name="create-task", description="Create a Task on the Project board.")

    async def invoke(
        self, project: str, title: str, description: str = "",
        dependencies: list[str] | None = None, assignee: str | None = None,
        root_task_id: str | None = None, execution_mode: str = "manual",
        lane_ref: str | None = None, hand_ref: str | None = None,
        host_selector: str | None = None,
        idempotency_key: str | None = None,
    ) -> dict:
        return self.channels.work_api.create_task(
            project, title, description=description, dependencies=dependencies,
            assignee=assignee, root_task_id=root_task_id,
            execution_mode=execution_mode, lane_ref=lane_ref, hand_ref=hand_ref,
            host_selector=host_selector, idempotency_key=idempotency_key,
        )


class UpdateTask(Tool):
    def __init__(self) -> None:
        super().__init__(name="update-task", description="Update Task content or execution selector.")

    async def invoke(self, project: str, task_id: str, title: str | None = None,
                     description: str | None = None, assignee: str | None = None,
                     execution_mode: str | None = None, lane_ref: str | None = None,
                     hand_ref: str | None = None,
                     host_selector: str | None = None, root_task_id: str | None = None,
                     expected_revision: str | None = None) -> dict:
        return self.channels.work_api.update_task(
            project, task_id, title=title, description=description,
            assignee=assignee, execution_mode=execution_mode, lane_ref=lane_ref,
            hand_ref=hand_ref,
            host_selector=host_selector, root_task_id=root_task_id,
            expected_revision=expected_revision,
        )


class MoveTask(Tool):
    def __init__(self) -> None:
        super().__init__(name="move-task", description="Move a Task to a native Kanboard lifecycle column.")

    async def invoke(self, project: str, task_id: str, status: str,
                     expected_revision: str | None = None) -> dict:
        return self.channels.work_api.move_task(
            project, task_id, status, expected_revision=expected_revision
        )


class AddDependency(Tool):
    def __init__(self) -> None:
        super().__init__(name="add-dependency", description="Make one Task wait for another Task; cycles are rejected.")

    async def invoke(self, project: str, task_id: str, depends_on: str) -> dict:
        return self.channels.work_api.add_dependency(project, task_id, depends_on)


class RemoveDependency(Tool):
    def __init__(self) -> None:
        super().__init__(name="remove-dependency", description="Remove one Task dependency edge.")

    async def invoke(self, project: str, task_id: str, depends_on: str) -> dict:
        return self.channels.work_api.remove_dependency(project, task_id, depends_on)


class ArchiveTask(Tool):
    def __init__(self) -> None:
        super().__init__(name="archive-task", description="Archive an unreferenced Task.")

    async def invoke(self, project: str, task_id: str) -> dict:
        return self.channels.work_api.archive_task(project, task_id)


class AddComment(Tool):
    def __init__(self) -> None:
        super().__init__(name="add-comment", description="Append a comment to a Task.")

    async def invoke(self, project: str, task_id: str, body: str) -> dict:
        return self.channels.work_api.add_comment(project, task_id, body)


class TaskAttempts(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="task-attempts",
            description="List Prefect run and Omnigent Session references for one Task.",
            read_only=True,
        )

    async def invoke(self, project: str, task_id: str, limit: int = 100) -> dict:
        return self.channels.automation_api.attempts(project, task_id, limit=limit)


class WorkRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="work",
            description="Own Project Tasks and their Kanboard dependency DAG.",
            instructions=(
                "Kanboard is the Task, lifecycle and dependency authority. Ready is derived from "
                "completed dependencies; do not create parallel lifecycle or dependency state. "
                "Enter the `context` child Role for Task-private execution context and handoffs."
            ),
            children=[TaskContextRole()],
            tools=[
                ListTasks(), GetTask(), ReadyTasks(), TaskGraph(), CreateTask(), UpdateTask(),
                MoveTask(), AddDependency(), RemoveDependency(), ArchiveTask(), AddComment(),
                TaskAttempts(),
            ],
        )


__all__ = ["WorkRole"]
