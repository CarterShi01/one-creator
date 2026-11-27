"""Small agent-facing surface over Work-authoritative Tasks; a Project is optional."""

from contexture import Role, Tool

from oc_app.capabilities.access import services
from oc_app.capabilities.change_operation_results import committed_owner_result

from .actions import action_skills
from .claim import ClaimRole
from .execution import RootTaskExecutionRole, TaskContextRole, TaskExecutionRole
from .planning_role import PlanningRole
from contexture.usage import Subjects


class ListTasks(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="list-tasks",
            description="List visible Tasks, optionally of one Project or (project=none) of no Project.",
            read_only=True,
        )

    async def invoke(self, project: str | None = None, include_archived: bool = False,
                     limit: int = 500) -> dict:
        return services(self).work_api.list_tasks(
            project=project, include_archived=include_archived, limit=limit
        )


class GetTask(Tool):
    def __init__(self) -> None:
        super().__init__(name="get-task", description="Read one Work-authoritative Task.", read_only=True)

    async def invoke(self, task_id: str, project: str | None = None) -> dict:
        return services(self).work_api.get_task(task_id, project=project)


class ReadyTasks(Tool):
    def __init__(self) -> None:
        super().__init__(name="ready-tasks", description="List Tasks whose dependencies are complete.", read_only=True)

    async def invoke(self, project: str | None = None, limit: int = 200) -> dict:
        return services(self).work_api.list_tasks(project=project, limit=min(int(limit), 500),
                                                  ready=True)


class SetContextBindings(Tool):
    def __init__(self) -> None:
        super().__init__(name="set-context-bindings", description="Pin selected Project, Task result and Team method references at the Task's revision; release a held Task before rebasing.")

    @committed_owner_result
    async def invoke(self, task_id: str, bindings: list[dict], expected_revision: str,
                     project: str | None = None) -> dict:
        return services(self).work_api.set_context_bindings(
            task_id, bindings, expected_revision=expected_revision, project=project,
        )


class ReadInputs(Tool):
    def __init__(self) -> None:
        super().__init__(name="read-inputs", description="Read only the Task's selected inputs with exact source versions and a UTF-8 byte budget; report unavailable or omitted sources.", read_only=True)

    async def invoke(self, task_id: str, project: str | None = None,
                     byte_budget: int = 262_144) -> dict:
        return services(self).work_api.read_inputs(
            task_id, project=project, byte_budget=byte_budget,
        )

class PrepareTask(Tool):
    def __init__(self) -> None:
        super().__init__(name="prepare-task", description="Prepare a recorded Task for Agent execution with explicit acceptance and a resumable execution contract at its revision.")

    @committed_owner_result
    async def invoke(self, task_id: str, acceptance: list[str], expected_revision: str,
                     brief: str = "") -> dict:
        return services(self).work_api.prepare_task(
            task_id, acceptance, expected_revision=expected_revision, brief=brief,
        )


class TaskGraph(Tool):
    def __init__(self) -> None:
        super().__init__(name="task-graph", description="Read the Task DAG, optionally of one Project, or one Root Task's complete dependency closure.", read_only=True)

    async def invoke(self, project: str | None = None, task_id: str | None = None,
                     limit: int = 1000) -> dict:
        return services(self).work_api.task_graph(project=project, task_id=task_id, limit=limit)


class CreateTask(Tool):
    def __init__(self) -> None:
        super().__init__(name="create-task", description="Create a Task; it may optionally belong to a Project.")

    @committed_owner_result
    async def invoke(
        self, title: str, project: str | None = None, description: str = "",
        dependencies: list[str] | None = None, assignee: str | None = None,
        allocation: dict | None = None,
        execution_mode: str = "manual",
        acceptance: list[str] | None = None,
        required_capabilities: list[str] | None = None,
        brief: str | None = None,
        spec: dict | None = None,
        idempotency_key: str | None = None,
        unattended: bool | None = None,
        machine: str | None = None,
        agent: str | None = None,
        affair_root_id: str | None = None,
    ) -> dict:
        return services(self).work_api.create_task(
            title, project=project, description=description, dependencies=dependencies,
            assignee=assignee, allocation=allocation,
            execution_mode=execution_mode, acceptance=acceptance,
            required_capabilities=required_capabilities, brief=brief, spec=spec,
            idempotency_key=idempotency_key, unattended=unattended, machine=machine, agent=agent,
            affair_root_id=affair_root_id,
        )


class UpdateTask(Tool):
    def __init__(self) -> None:
        super().__init__(name="update-task", description="Update Task content, Profile assignment, or execution mode.")

    @committed_owner_result
    async def invoke(self, task_id: str, project: str | None = None, title: str | None = None,
                     description: str | None = None, assignee: str | None = None,
                     allocation: dict | None = None,
                     execution_mode: str | None = None,
                     expected_revision: str | None = None, unattended: bool | None = None,
                     machine: str | None = None, agent: str | None = None) -> dict:
        return services(self).work_api.update_task(
            task_id, project=project, title=title, description=description,
            assignee=assignee, allocation=allocation, execution_mode=execution_mode,
            expected_revision=expected_revision, unattended=unattended, machine=machine, agent=agent,
        )


class MoveTask(Tool):
    def __init__(self) -> None:
        super().__init__(name="move-task", description="Move a Task to a lifecycle column.")

    @committed_owner_result
    async def invoke(self, task_id: str, status: str, project: str | None = None,
                     expected_revision: str | None = None) -> dict:
        return services(self).work_api.move_task(
            task_id, status, project=project, expected_revision=expected_revision
        )


class AddDependency(Tool):
    def __init__(self) -> None:
        super().__init__(name="add-dependency", description="Make one Task wait for another Task; cycles are rejected.")

    @committed_owner_result
    async def invoke(self, task_id: str, depends_on: str, project: str | None = None,
                     dependency_scope: str | None = None, expected_revision: str | None = None) -> dict:
        return services(self).work_api.add_dependency(
            task_id, depends_on, project=project, dependency_scope=dependency_scope,
            expected_revision=expected_revision,
        )


class RemoveDependency(Tool):
    def __init__(self) -> None:
        super().__init__(name="remove-dependency", description="Remove one Task dependency edge.")

    @committed_owner_result
    async def invoke(self, task_id: str, depends_on: str, project: str | None = None,
                     expected_revision: str | None = None) -> dict:
        return services(self).work_api.remove_dependency(
            task_id, depends_on, project=project, expected_revision=expected_revision,
        )


class ArchiveTask(Tool):
    def __init__(self) -> None:
        super().__init__(name="archive-task", description="Archive an unreferenced Task.")

    @committed_owner_result
    async def invoke(self, task_id: str, project: str | None = None) -> dict:
        return services(self).work_api.archive_task(task_id, project=project)


class AddComment(Tool):
    def __init__(self) -> None:
        super().__init__(name="add-comment", description="Append a comment to a Task.")

    async def invoke(self, task_id: str, body: str, project: str | None = None) -> dict:
        return services(self).work_api.add_comment(task_id, body, project=project)


class ListComments(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="list-comments",
            description="Read a Task's comments oldest first, with author and time; use it to follow replies.",
            read_only=True,
        )

    async def invoke(self, task_id: str, project: str | None = None) -> dict:
        return services(self).work_api.list_comments(task_id, project=project)


class TaskLease(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="task-lease",
            description="Read who holds a Task, its earlier attempts and its progress timeline.",
            read_only=True,
        )

    async def invoke(self, task_id: str, project: str | None = None, limit: int = 100) -> dict:
        return services(self).work_lease_api.task_lease(task_id, project=project, limit=limit)


class ControlTask(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="control-task",
            description="Stop, pause, resume or steer the Agent that holds a Task.",
        )

    async def invoke(self, task_id: str, action: str, project: str | None = None,
                     note: str = "", expected_control_revision: int | None = None,
                     scope: str = "task", expected_revision: str | None = None) -> dict:
        return services(self).work_lease_api.control_task(
            task_id, action, project=project, note=note,
            expected_control_revision=expected_control_revision,
            scope=scope, expected_revision=expected_revision,
        )


class AnswerTaskQuestion(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="answer-task-question",
            description="Answer the open question of the Agent that holds a Task.",
        )

    async def invoke(self, task_id: str, answer: str, project: str | None = None,
                     question_id: str | None = None) -> dict:
        return services(self).work_lease_api.answer_question(
            task_id, answer, project=project, question_id=question_id,
        )


class DispatchStatus(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="dispatch-status",
            description="See paused scopes, held and waiting Tasks, and the Agents connected to OC.",
            read_only=True,
        )

    async def invoke(self, project: str | None = None) -> dict:
        return services(self).work_lease_api.dispatch_status(project)


class SetDispatchPause(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="set-dispatch-pause",
            description="Pause or resume handing Tasks to Agents, for one project or everywhere.",
        )

    async def invoke(self, paused: bool, project: str | None = None, note: str = "") -> dict:
        return services(self).work_lease_api.set_dispatch_pause(
            paused, project=project, note=note,
        )


class WorkRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="work",
            description="Manage Tasks, status, dependencies, plans and leases; not Project direction or identity.",
            instructions=(
                "OC Work is the Task, lifecycle and dependency authority. A Task may optionally "
                "belong to a Project; its id alone addresses it, and project=none selects Tasks "
                "without a Project. Ready is derived from "
                "completed dependencies; do not create parallel lifecycle or dependency state. "
                "A complete affair has one stable Root Task and explicit execution members. "
                "Prerequisites never change that identity. Use affair prerequisites between whole "
                "affairs, and task prerequisites for individual steps. "
                "Enter `planning` to preview and commit a small Task DAG. An Agent executing a Task enters "
                "task-execution or root-task-execution from Work's server-selected execution "
                "descriptor; do not guess Root identity or bypass their Publications."
            ),
            children=[PlanningRole(), TaskExecutionRole(), RootTaskExecutionRole(), TaskContextRole(),
                      ClaimRole()],
            skills=action_skills(),
            tools=[
                ListTasks(), GetTask(), ReadyTasks(), TaskGraph(), CreateTask(), UpdateTask(),
                SetContextBindings(), ReadInputs(), PrepareTask(),
                MoveTask(), AddDependency(), RemoveDependency(), ArchiveTask(), AddComment(),
                ListComments(), TaskLease(), ControlTask(),
                AnswerTaskQuestion(), DispatchStatus(), SetDispatchPause(),
            ],
        )

# Which business objects each call touches, for the usage ledger (Contexture ADR 026).
_TASK = Subjects.template("work://task/{task_id}")
GetTask.subjects = _TASK
SetContextBindings.subjects = _TASK
ReadInputs.subjects = _TASK
PrepareTask.subjects = _TASK
UpdateTask.subjects = _TASK
MoveTask.subjects = _TASK
ArchiveTask.subjects = _TASK
AddComment.subjects = _TASK
ListComments.subjects = _TASK
AddDependency.subjects = _TASK
RemoveDependency.subjects = _TASK
TaskLease.subjects = _TASK
ControlTask.subjects = _TASK
AnswerTaskQuestion.subjects = _TASK


__all__ = ["WorkRole"]
